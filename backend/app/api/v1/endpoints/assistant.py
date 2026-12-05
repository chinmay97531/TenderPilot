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
from app.assistant.evidence import SUSPICIOUS, EvidenceScope, topics
from app.assistant.schemas import Answer, ConversationView, MessageInput, MessageView, NameInput
from app.core.config import Settings
from app.db.models.assistant import Conversation
from app.db.models.tender import Tender
from app.eligibility.local_assessment import AccountAssessmentContext
from app.preparation.assistant import AccountPreparationContext, requested_section
from app.retrieval.provider import EmbeddingError

router = APIRouter(dependencies=[Depends(protect_write)])
ROOT = "/tenders/{tender_id}/assistant"


def configuration(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if not settings.assistant_enabled or not settings.rag_enabled:
        raise HTTPException(404)
    if not settings.assistant_available:
        raise HTTPException(503, "Assistant provider unavailable")
    return settings


async def access(request: Request, session: Session, tender: UUID) -> Settings:
    settings = configuration(request)
    if await session.get(Tender, tender) is None:
        raise HTTPException(404)
    return settings


async def owner(
    request: Request,
    session: Session,
    user: CurrentUser,
    tender: UUID,
    conversation: UUID,
    *,
    lock: bool = False,
) -> Conversation:
    configuration(request)
    entry = await repository.owned(session, user.user.id, tender, conversation, lock=lock)
    if entry is None:
        raise HTTPException(404)
    return entry


@router.get(ROOT + "/status")
async def status(
    request: Request, tender_id: UUID, user: CurrentUser, session: Session
) -> dict[str, bool | str]:
    cfg = await access(request, session, tender_id)
    await session.rollback()
    model = EvidenceScope(request.app.state.sessions, cfg, tender_id, "")
    return {"enabled": True, "mode": cfg.assistant_provider, "documents_ready": await model.ready()}


@router.get(ROOT + "/conversations")
async def conversations(
    request: Request,
    tender_id: UUID,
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


@router.post(ROOT + "/conversations", status_code=201)
async def create(
    request: Request,
    tender_id: UUID,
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


@router.get(ROOT + "/conversations/{conversation_id}/messages")
async def messages(
    request: Request,
    tender_id: UUID,
    conversation_id: UUID,
    user: CurrentUser,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> list[MessageView]:
    await owner(request, session, user, tender_id, conversation_id)
    return await repository.history(session, conversation_id, tender_id, offset)


@router.patch(ROOT + "/conversations/{conversation_id}")
async def rename(
    request: Request,
    tender_id: UUID,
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


@router.delete(ROOT + "/conversations/{conversation_id}", status_code=204)
async def delete(
    request: Request,
    tender_id: UUID,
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


@router.post(ROOT + "/conversations/{conversation_id}/messages")
async def send(
    request: Request,
    tender_id: UUID,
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
    message, previous, problem = await repository.reserve(session, row, body.question, cfg)
    if message is None:
        raise HTTPException(409, problem)
    ident = message.id
    user_id = user.user.id
    await session.commit()
    sessions = request.app.state.sessions
    question = contextual_question(body.question, previous)
    eligibility = AccountAssessmentContext(sessions, user_id, tender_id)
    preparation = AccountPreparationContext(sessions, user_id, tender_id)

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
                    )
                    section = (
                        requested_section(body.question)
                        if not SUSPICIOUS.search(body.question)
                        else None
                    )
                    if (
                        "eligibility assessment" in body.question.casefold()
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
                    elif section:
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
                if isinstance(exc, ModelHTTPError) and exc.status_code == 429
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
