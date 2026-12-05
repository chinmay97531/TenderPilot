import asyncio
import logging
from typing import Annotated, Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field, ValidationError
from pydantic_ai.exceptions import (
    ModelHTTPError,
    ModelRequestRejectedError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.models.function import FunctionModel

from app.accounts.schemas import Input
from app.accounts.security import CurrentUser, Session, protect_write, rate_limit
from app.ai.gemini import gemini_model
from app.assistant.agent import offline_response, run
from app.assistant.evidence import EvidenceScope
from app.db.models.requirements import RequirementRevision
from app.eligibility import gemini_extraction
from app.eligibility.local_assessment import (
    Assessment,
    coverage,
    owned_assessments,
    persist,
    profile_summary,
    view,
)
from app.eligibility.private_review import (
    METHOD,
    Contents,
    QuoteRef,
    ReviewInput,
    RuleDraft,
    candidate,
    latest,
    resolve_sources,
    save_review,
    tender_for,
)
from app.eligibility.repository import get_profile, opportunity, source_fingerprint
from app.retrieval.chunking import normalize
from app.retrieval.provider import EmbeddingError

router = APIRouter(dependencies=[Depends(protect_write)], tags=["local eligibility"])
ROOT = "/tenders/{tender_id}/eligibility"
logger = logging.getLogger(__name__)


class ExtractionInput(Input):
    query: str = Field("Summarize this tender", min_length=2, max_length=360)


def operator(principal: CurrentUser) -> UUID:
    if principal.user.role != "admin":
        raise HTTPException(403)
    return principal.user.id


def published(revision: RequirementRevision | None, signature: str) -> dict[str, Any] | None:
    if not revision:
        return None
    contents = Contents.model_validate(revision.contents)
    return {
        "id": revision.id,
        "revision": revision.revision,
        "stage": revision.stage,
        "stale": revision.source_fingerprint != signature,
        "created_at": revision.created_at,
        "coverage": coverage(contents),
        "contents": contents,
    }


def record_event(request: Request, title: str, revision: RequirementRevision) -> None:
    logger.info(
        title,
        extra={
            "event_fields": {"request_id": request.state.request_id, "revision": str(revision.id)}
        },
    )


@router.get(ROOT + "/requirements")
async def requirements(tender_id: UUID, principal: CurrentUser, session: Session) -> dict[str, Any]:
    tender = await tender_for(session, tender_id)
    return {
        "review": published(
            await latest(session, tender_id), await source_fingerprint(session, tender)
        )
    }


@router.post(ROOT + "/requirements/extract", status_code=201)
async def extract(
    tender_id: UUID,
    request: Request,
    session: Session,
    body: ExtractionInput,
    reviewer: Annotated[UUID, Depends(operator)],
) -> dict[str, Any]:
    cfg = request.app.state.settings
    if not cfg.rag_enabled:
        raise HTTPException(409, "Index the tender documents before extracting requirements")
    await rate_limit(request, "eligibility-extract", str(reviewer), count=6)
    tender = await tender_for(session, tender_id)
    old_source = await source_fingerprint(session, tender)
    previous = await latest(session, tender_id)
    old_review = previous.id if previous else None
    await session.rollback()
    real = cfg.requirement_allow_external
    if real and (
        cfg.assistant_provider != "gemini"
        or not cfg.assistant_allow_external_private
        or not cfg.rag_allow_external_private
        or cfg.rag_provider != "gemini"
        or not cfg.gemini_api_key
    ):
        raise HTTPException(503, "Gemini requirement extraction unavailable")
    scope = EvidenceScope(request.app.state.sessions, cfg, tender_id, body.query, external=real)
    proposals: list[tuple[RuleDraft, QuoteRef, QuoteRef | None]] = []
    usage: dict[str, int] = {}
    refs: list[QuoteRef] = []
    try:
        async with asyncio.timeout(cfg.assistant_timeout), request.app.state.assistant_slots:
            if real and cfg.gemini_api_key:
                async with gemini_model(cfg, cfg.assistant_model, cfg.assistant_timeout) as model:
                    proposals, usage = await gemini_extraction.extract_proposals(scope, model)
                refs = [
                    reference
                    for _, quote, waiver in proposals
                    for reference in (quote, waiver)
                    if reference
                ]
            else:
                answer = await run(scope, override=FunctionModel(offline_response))
                refs = [
                    QuoteRef(chunk_id=item.chunk_id, passage=item.passage)
                    for item in answer.answer.citations
                ]
    except ModelHTTPError as exc:
        if exc.status_code == 429:
            raise HTTPException(429, "Gemini generation quota reached") from None
        raise HTTPException(503, "Candidate extraction unavailable") from None
    except EmbeddingError as exc:
        if exc.code == "embedding_rate_limit":
            raise HTTPException(429, "Gemini embedding quota reached") from None
        raise HTTPException(503, "Candidate extraction unavailable") from None
    except (
        TimeoutError,
        ValueError,
        httpx.TransportError,
        UnexpectedModelBehavior,
        UsageLimitExceeded,
        ModelRequestRejectedError,
    ):
        raise HTTPException(503, "Candidate extraction unavailable") from None
    if not refs:
        raise HTTPException(409, "No relevant indexed clauses were found")
    tender = await tender_for(session, tender_id, lock=True)
    signature = await source_fingerprint(session, tender)
    previous = await latest(session, tender_id)
    if signature != old_source or old_review != (previous.id if previous else None):
        raise HTTPException(409, "Tender evidence or review changed during extraction")
    sources = await resolve_sources(session, tender_id, refs)
    if real:
        items = [
            gemini_extraction.candidate(
                rule,
                sources[quote.chunk_id, normalize(quote.passage)],
                sources[waiver.chunk_id, normalize(waiver.passage)] if waiver else None,
            )
            for rule, quote, waiver in proposals
        ]
    else:
        items = [
            candidate(source)
            for source in sorted(
                sources.values(),
                key=lambda row: (str(row.document_id), row.page_start, row.passage),
            )
        ]
    contents = Contents(
        method=gemini_extraction.METHOD if real else METHOD,
        model=cfg.assistant_model if real else None,
        usage=usage,
        items=list({item.id: item for item in items}.values()),
    )
    if previous and previous.source_fingerprint == signature:
        old_contents = Contents.model_validate(previous.contents)
        combined = {item.id: item for item in old_contents.items}
        for item in contents.items:
            combined.setdefault(item.id, item)
        if len(combined) > 60:
            raise HTTPException(409, "Review the existing requirements before extracting more")
        contents.items = list(combined.values())
    revision = RequirementRevision(
        tender_id=tender_id,
        reviewer_id=reviewer,
        stage="extracted",
        revision=previous.revision + 1 if previous else 1,
        source_fingerprint=signature,
        contents=contents.model_dump(mode="json"),
    )
    session.add(revision)
    await session.flush()
    payload = published(revision, signature)
    await session.commit()
    record_event(request, "eligibility.candidates_saved", revision)
    return {"review": payload}


@router.post(ROOT + "/requirements/review", status_code=201)
async def review(
    tender_id: UUID,
    request: Request,
    session: Session,
    body: ReviewInput,
    reviewer: Annotated[UUID, Depends(operator)],
) -> dict[str, Any]:
    await rate_limit(request, "eligibility-review", str(reviewer), count=12)
    tender = await tender_for(session, tender_id, lock=True)
    try:
        revision = await save_review(session, tender, reviewer, body)
    except ValidationError:
        raise HTTPException(422, "The reviewed requirement or exemption is invalid") from None
    data = published(revision, revision.source_fingerprint)
    await session.commit()
    record_event(request, "eligibility.review_saved", revision)
    return {"review": data}


@router.get(ROOT + "/requirements/history")
async def review_history(
    tender_id: UUID,
    session: Session,
    reviewer: Annotated[UUID, Depends(operator)],
    offset: Annotated[int, Query(ge=0, le=2000)] = 0,
) -> list[dict[str, Any] | None]:
    from sqlalchemy import select

    tender = await tender_for(session, tender_id)
    fingerprint = await source_fingerprint(session, tender)
    rows = await session.scalars(
        select(RequirementRevision)
        .where(RequirementRevision.tender_id == tender.id)
        .order_by(RequirementRevision.revision.desc())
        .offset(offset)
        .limit(10)
    )
    return [{**(published(row, fingerprint) or {}), "reviewer_id": row.reviewer_id} for row in rows]


@router.get(ROOT)
async def assessment(tender_id: UUID, principal: CurrentUser, session: Session) -> dict[str, Any]:
    tender = await tender_for(session, tender_id)
    profile = await get_profile(session, principal.user.id)
    revision = await latest(session, tender_id)
    fingerprint = await source_fingerprint(session, tender)
    current = (
        revision
        if revision and revision.stage == "reviewed" and revision.source_fingerprint == fingerprint
        else None
    )
    rows = await owned_assessments(session, profile, tender_id, limit=1) if profile else []
    return {
        "profile": profile_summary(profile) if profile else None,
        "review": published(revision, fingerprint),
        "assessment": view(*rows[0], tender, profile, current) if rows and profile else None,
        "open": opportunity(tender),
    }


@router.post(ROOT)
async def calculate(
    tender_id: UUID, request: Request, principal: CurrentUser, session: Session
) -> Assessment:
    await rate_limit(request, "local-assessment", str(principal.user.id), count=20)
    tender = await tender_for(session, tender_id)
    profile = await get_profile(session, principal.user.id, lock=True)
    revision = await latest(session, tender_id)
    if not (
        profile
        and revision
        and revision.stage == "reviewed"
        and opportunity(tender)
        and revision.source_fingerprint == await source_fingerprint(session, tender)
    ):
        raise HTTPException(
            409, "Current reviewed requirements and a business profile are required"
        )
    record = await persist(session, profile, revision, tender)
    if not record:
        raise HTTPException(409, "There are no verified rules for this tender")
    answer = view(record, revision.revision, tender, profile, revision)
    await session.commit()
    return answer


@router.get(ROOT + "/history")
async def history(
    tender_id: UUID,
    principal: CurrentUser,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
    assessment_id: UUID | None = None,
) -> list[Assessment]:
    tender = await tender_for(session, tender_id)
    profile = await get_profile(session, principal.user.id)
    revision = await latest(session, tender_id)
    current = (
        revision
        if revision
        and revision.stage == "reviewed"
        and revision.source_fingerprint == await source_fingerprint(session, tender)
        else None
    )
    rows = (
        [
            view(row, number, tender, profile, current)
            for row, number in await owned_assessments(
                session, profile, tender_id, assessment_id, offset=offset
            )
        ]
        if profile
        else []
    )
    if assessment_id and not rows:
        raise HTTPException(404)
    return rows
