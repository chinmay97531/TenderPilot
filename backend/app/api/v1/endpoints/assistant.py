import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

import anyio
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic_ai.exceptions import (
    ModelHTTPError,
    ModelRequestRejectedError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.accounts.security import CurrentUser, Session, protect_write, rate_limit
from app.assistant import repository
from app.assistant.agent import RunResult, run
from app.assistant.discovery import discover
from app.assistant.evidence import SUSPICIOUS, EvidenceScope, topics
from app.assistant.schemas import (
    Answer,
    CatalogScope,
    ConversationView,
    MessageInput,
    MessageView,
    NameInput,
)
from app.core.config import Settings
from app.db.models.assistant import Conversation
from app.db.models.tender import Tender, TenderDocument
from app.eligibility.local_assessment import AccountAssessmentContext
from app.preparation.assistant import AccountPreparationContext, requested_section
from app.retrieval.provider import EmbeddingError

router = APIRouter(dependencies=[Depends(protect_write)])
ROOT = "/tenders/{tender_id}/assistant"
catalog_router = APIRouter(prefix="/assistant", dependencies=[Depends(protect_write)])


def path_scope(request: Request) -> UUID | None:
    raw = request.path_params.get("tender_id")
    if raw is None:
        return None
    try:
        return UUID(raw)
    except ValueError:
        raise HTTPException(422, "Invalid tender ID") from None


TenderScope = Annotated[UUID | None, Depends(path_scope)]


async def validate_scope(session: Session, catalog: CatalogScope) -> None:
    if catalog.tender_ids:
        visible = await session.scalars(
            select(Tender.id).where(
                Tender.catalog_visible.is_(True), Tender.id.in_(catalog.tender_ids)
            )
        )
        if set(visible) != set(catalog.tender_ids):
            raise HTTPException(404)
    if catalog.document_ids:
        visible = await session.scalars(
            select(TenderDocument.id)
            .join(Tender, Tender.id == TenderDocument.tender_id)
            .where(
                *repository.visible_source(None),
                TenderDocument.id.in_(catalog.document_ids),
            )
        )
        if set(visible) != set(catalog.document_ids):
            raise HTTPException(404)


def configuration(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if not settings.assistant_enabled or not settings.rag_enabled:
        raise HTTPException(404, headers={"X-TenderPilot-Assistant-State": "disabled"})
    if request.path_params.get("tender_id") is None and (
        settings.assistant_provider == "openai"
        or (settings.app_env == "production" and settings.assistant_provider == "mock")
    ):
        raise HTTPException(
            503, headers={"X-TenderPilot-Assistant-State": "provider_not_configured"}
        )
    if not settings.assistant_available or (
        settings.rag_allow_external_queries and not settings.embedding_available
    ):
        raise HTTPException(
            503, headers={"X-TenderPilot-Assistant-State": "provider_not_configured"}
        )
    return settings


async def access(request: Request, session: Session, tender: UUID | None) -> Settings:
    settings = configuration(request)
    if tender is not None and await session.get(Tender, tender) is None:
        raise HTTPException(404)
    return settings


async def owner(
    request: Request,
    session: Session,
    user: CurrentUser,
    tender: UUID | None,
    conversation: UUID,
    *,
    lock: bool = False,
) -> Conversation:
    configuration(request)
    entry = await repository.owned(session, user.user.id, tender, conversation, lock=lock)
    if entry is None:
        raise HTTPException(404)
    return entry


@catalog_router.get("/status")
@router.get(ROOT + "/status")
async def status(
    request: Request, tender_id: TenderScope, user: CurrentUser, session: Session
) -> dict[str, bool | str]:
    cfg = await access(request, session, tender_id)
    await session.rollback()
    model = EvidenceScope(
        request.app.state.sessions,
        cfg,
        tender_id,
        "",
        catalog_scope=CatalogScope() if tender_id is None else None,
    )
    return {"enabled": True, "mode": cfg.assistant_provider, "documents_ready": await model.ready()}


@catalog_router.get("/conversations")
@router.get(ROOT + "/conversations")
async def conversations(
    request: Request,
    tender_id: TenderScope,
    user: CurrentUser,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> list[ConversationView]:
    await access(request, session, tender_id)
    rows = await session.scalars(
        select(Conversation)
        .where(
            Conversation.tender_id == tender_id,
            Conversation.user_id == user.user.id,
        )
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .offset(offset)
        .limit(25)
    )
    return [ConversationView.model_validate(row) for row in rows]


@catalog_router.post("/conversations", status_code=201)
@router.post(ROOT + "/conversations", status_code=201)
async def create(
    request: Request,
    tender_id: TenderScope,
    user: CurrentUser,
    session: Session,
    body: NameInput,
) -> ConversationView:
    cfg = await access(request, session, tender_id)
    await rate_limit(
        request, "assistant-create", str(user.user.id), count=cfg.assistant_requests_per_minute
    )
    # The account row serializes concurrent requests against the storage cap.
    await session.refresh(user.user, with_for_update={"key_share": True})
    count = await session.scalar(
        select(func.count())
        .select_from(Conversation)
        .where(
            Conversation.user_id == user.user.id,
        )
    )
    if count is not None and count >= 50:
        raise HTTPException(409, "Conversation limit reached")
    record = Conversation(tender_id=tender_id, user_id=user.user.id, title=body.title)
    session.add(record)
    await session.flush()
    view = ConversationView.model_validate(record)
    await session.commit()
    return view


@catalog_router.get("/conversations/{conversation_id}/messages")
@router.get(ROOT + "/conversations/{conversation_id}/messages")
async def messages(
    request: Request,
    tender_id: TenderScope,
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> list[MessageView]:
    await owner(request, session, user, tender_id, conversation_id)
    return await repository.history(session, conversation_id, tender_id, offset)


@catalog_router.patch("/conversations/{conversation_id}")
@router.patch(ROOT + "/conversations/{conversation_id}")
async def rename(
    request: Request,
    tender_id: TenderScope,
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
    body: NameInput,
) -> ConversationView:
    row = await owner(request, session, user, tender_id, conversation_id, lock=True)
    row.title = body.title
    view = ConversationView.model_validate(row)
    await session.commit()
    return view


@catalog_router.delete("/conversations/{conversation_id}", status_code=204)
@router.delete(ROOT + "/conversations/{conversation_id}", status_code=204)
async def delete(
    request: Request,
    tender_id: TenderScope,
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
) -> Response:
    row = await owner(request, session, user, tender_id, conversation_id, lock=True)
    await session.delete(row)
    await session.commit()
    return Response(status_code=204, headers={"Cache-Control": "private, no-store"})


def event(kind: str, data: object) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"


def contextual_question(current: str, previous: list[str]) -> str:
    prefix = ("and ", "what about ", "how about ", "is it ", "does that ", "can they ")
    if current.lower().startswith(prefix) and not topics(current):
        for prior in previous:
            if topics(prior) and not SUSPICIOUS.search(prior):
                return f"{prior[:160]} {current[:199]}"
    return current[:360]


@catalog_router.post("/conversations/{conversation_id}/messages")
@router.post(ROOT + "/conversations/{conversation_id}/messages")
async def send(
    request: Request,
    tender_id: TenderScope,
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
    body: MessageInput,
) -> StreamingResponse:
    cfg = configuration(request)
    await rate_limit(
        request, "assistant-message", str(user.user.id), count=cfg.assistant_requests_per_minute
    )
    row = await owner(request, session, user, tender_id, conversation_id, lock=True)
    catalog = None
    if tender_id is None:
        catalog = body.scope or CatalogScope()
        await validate_scope(session, catalog)
    elif body.scope is not None:
        raise HTTPException(422, "Use the catalog assistant to select a scope")
    message, previous, problem = await repository.reserve(session, row, body.question, cfg)
    if message is None:
        raise HTTPException(409, problem)
    ident = message.id
    user_id = user.user.id
    await session.commit()
    sessions = request.app.state.sessions
    question = contextual_question(body.question, previous)
    eligibility = AccountAssessmentContext(sessions, user_id, tender_id) if tender_id else None
    preparation = AccountPreparationContext(sessions, user_id, tender_id) if tender_id else None

    async def generate() -> AsyncIterator[str]:
        async def answer() -> Answer | None:
            async with asyncio.timeout(cfg.assistant_timeout):
                async with request.app.state.assistant_slots:
                    scope = EvidenceScope(
                        sessions,
                        cfg,
                        tender_id,
                        question,
                        external=cfg.assistant_provider != "mock",
                        eligibility=eligibility,
                        preparation=preparation,
                        catalog_scope=catalog,
                    )
                    section = (
                        requested_section(body.question)
                        if not SUSPICIOUS.search(body.question)
                        else None
                    )
                    discovery = None
                    if catalog and not SUSPICIOUS.search(body.question):
                        async with sessions() as lookup:
                            discovery = await discover(lookup, body.question, catalog)
                    if discovery is not None:
                        result = RunResult(discovery, {"requests": 0, "tool_calls": 0})
                    elif (
                        eligibility is not None
                        and "eligibility assessment" in body.question.casefold()
                        and not SUSPICIOUS.search(body.question)
                    ):
                        explanation = await eligibility.explanation()
                        response = Answer(
                            answer=(
                                "This explanation uses your deterministic eligibility assessment."
                                if explanation
                                else "Run an assessment against verified rules."
                            ),
                            status="answered"
                            if explanation and not explanation.stale
                            else "insufficient_evidence",
                            next_actions=explanation.actions if explanation else [],
                            assessment_status=explanation.status if explanation else None,
                            assessment_sources=explanation.citations if explanation else [],
                        )
                        result = RunResult(response, {"requests": 0, "tool_calls": 0})
                    elif section and preparation is not None:
                        result = RunResult(
                            await preparation.explain(section), {"requests": 0, "tool_calls": 0}
                        )
                    else:
                        result = await run(scope)
                    return await repository.finish(sessions, ident, tender_id, cfg, result)

        task = asyncio.create_task(answer())
        try:
            yield event("progress", {"id": str(ident), "stage": "reviewing_evidence"})
            while not task.done():
                done, _ = await asyncio.wait((task,), timeout=0.75)
                if not done:
                    yield ": keepalive\n\n"
            answer_result = task.result()
            if answer_result is not None:
                yield event(
                    "answer", {"id": str(ident), "answer": answer_result.model_dump(mode="json")}
                )
            else:
                yield event("failure", {"code": "conversation_unavailable"})
        except (
            TimeoutError,
            httpx.TransportError,
            UsageLimitExceeded,
            ModelHTTPError,
            ModelRequestRejectedError,
            UnexpectedModelBehavior,
            EmbeddingError,
            SQLAlchemyError,
            ValueError,
            RuntimeError,
        ) as exc:
            code = (
                "timeout"
                if isinstance(exc, TimeoutError)
                else "usage_limit"
                if isinstance(exc, UsageLimitExceeded)
                else "provider_rate_limited"
                if (isinstance(exc, ModelHTTPError) and exc.status_code == 429)
                or (isinstance(exc, EmbeddingError) and exc.code == "embedding_rate_limit")
                else "assistant_unavailable"
            )
            await repository.fail(sessions, ident, code)
            yield event("failure", {"code": code})
        finally:
            if not task.done():
                task.cancel()
            with anyio.move_on_after(3, shield=True):
                await asyncio.gather(task, return_exceptions=True)
                await repository.fail(sessions, ident, "disconnected", cancelled=True)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )
