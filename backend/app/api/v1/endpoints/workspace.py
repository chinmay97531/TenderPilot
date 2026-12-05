from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.accounts.profile import ProfileView
from app.accounts.schemas import Acknowledgment
from app.accounts.security import CurrentUser, Session, configuration, protect_write, rate_limit
from app.alerts.schemas import (
    NotificationView,
    PreparationSummary,
    SavedSearchView,
    SavedTenderView,
)
from app.alerts.service import list_saved, preparation_summaries, track_saved, untrack_saved
from app.api.v1.endpoints.alerts import _search_view, list_notices
from app.api.v1.endpoints.profile import view
from app.core.config import Settings
from app.db.models.account import EligibilityAssessment, SavedTender, ViewedTender
from app.db.models.alerts import Notification, SavedSearch
from app.db.models.tender import Tender
from app.eligibility.recommendations import Recommendation, cached_recommendations
from app.eligibility.repository import (
    current_releases,
    fingerprint,
    get_profile,
    opportunity,
    public_tender,
)
from app.eligibility.rules import Result
from app.repositories.tenders import tender_rows
from app.schemas.tenders import TenderSummary

router = APIRouter(tags=["account workspace"], dependencies=[Depends(protect_write)])
Offset = Annotated[int, Query(ge=0, le=5000)]


class AssessmentSummary(BaseModel):
    tender_id: UUID
    tender_title: str
    assessment_id: UUID
    overall: str
    stale: bool
    gaps: int
    ready_documents: int
    required_documents: int


class Dashboard(BaseModel):
    profile: ProfileView
    saved: list[SavedTenderView]
    upcoming: list[TenderSummary]
    recently_viewed: list[TenderSummary]
    recommendations: list[Recommendation]
    assessments: list[AssessmentSummary]
    preparations: list[PreparationSummary]
    searches: list[SavedSearchView]
    notices: list[NotificationView]
    unread: int


@router.get("/saved-tenders")
async def saved(
    principal: CurrentUser,
    session: Session,
    offset: Offset = 0,
    sort: Annotated[Literal["saved", "deadline", "relevance"], Query()] = "saved",
    status: Annotated[Literal["active", "expired", "cancelled", "unknown"] | None, Query()] = None,
) -> list[SavedTenderView]:
    return await list_saved(session, principal.user.id, offset=offset, sort=sort, status=status)


@router.get("/saved-tenders/{tender_id}", response_model=dict[str, bool])
async def saved_status(
    tender_id: UUID, principal: CurrentUser, session: Session
) -> dict[str, bool]:
    await public_tender(session, tender_id)
    return {"saved": await session.get(SavedTender, (principal.user.id, tender_id)) is not None}


@router.put("/saved-tenders/{tender_id}")
async def save_tender(tender_id: UUID, principal: CurrentUser, session: Session) -> Acknowledgment:
    tender = await public_tender(session, tender_id)
    await session.execute(
        insert(SavedTender)
        .values(tender_id=tender_id, user_id=principal.user.id)
        .on_conflict_do_nothing()
    )
    await track_saved(session, principal.user.id, tender)
    await session.commit()
    return Acknowledgment()


@router.delete("/saved-tenders/{tender_id}")
async def unsave_tender(
    tender_id: UUID, principal: CurrentUser, session: Session
) -> Acknowledgment:
    await session.execute(
        delete(SavedTender).where(
            SavedTender.user_id == principal.user.id,
            SavedTender.tender_id == tender_id,
        )
    )
    await untrack_saved(session, principal.user.id, tender_id)
    await session.commit()
    return Acknowledgment()


@router.put("/viewed-tenders/{tender_id}")
async def record_view(
    tender_id: UUID, request: Request, principal: CurrentUser, session: Session
) -> Acknowledgment:
    await rate_limit(request, "tender-view", str(principal.user.id), count=60)
    await public_tender(session, tender_id)
    await session.refresh(principal.user, with_for_update={"key_share": True})
    user_id = principal.user.id
    await session.execute(
        insert(ViewedTender)
        .values(user_id=user_id, tender_id=tender_id)
        .on_conflict_do_update(
            index_elements=[ViewedTender.user_id, ViewedTender.tender_id],
            set_={"viewed_at": func.now()},
        )
    )
    expired = (
        select(ViewedTender.tender_id)
        .where(ViewedTender.user_id == user_id)
        .order_by(ViewedTender.viewed_at.desc(), ViewedTender.tender_id)
        .offset(50)
    )
    await session.execute(
        delete(ViewedTender).where(
            ViewedTender.user_id == user_id, ViewedTender.tender_id.in_(expired)
        )
    )
    await session.commit()
    return Acknowledgment()


@router.get("/recommendations")
async def recommend(
    request: Request,
    principal: CurrentUser,
    session: Session,
    settings: Annotated[Settings, Depends(configuration)],
    offset: Offset = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[Recommendation]:
    return await cached_recommendations(
        session,
        await get_profile(session, principal.user.id),
        request.app.state.cache,
        settings,
        offset=offset,
        limit=limit,
    )


@router.get("/account-dashboard")
async def dashboard(
    request: Request,
    principal: CurrentUser,
    session: Session,
    settings: Annotated[Settings, Depends(configuration)],
) -> Dashboard:
    profile = await get_profile(session, principal.user.id)
    entries = await list_saved(session, principal.user.id)
    recent: list[AssessmentSummary] = []
    if profile:
        rows = (
            await session.execute(
                select(EligibilityAssessment, Tender)
                .join(Tender, Tender.id == EligibilityAssessment.tender_id)
                .where(
                    EligibilityAssessment.profile_id == profile.id, Tender.catalog_visible.is_(True)
                )
                .order_by(EligibilityAssessment.created_at.desc())
                .limit(8)
            )
        ).all()
        assessment_ids = [row.id for row, _ in rows]
        from app.db.models.account import ChecklistProgress

        readiness = {
            ident: count
            for ident, count in (
                await session.execute(
                    select(ChecklistProgress.assessment_id, func.count())
                    .where(
                        ChecklistProgress.assessment_id.in_(assessment_ids),
                        ChecklistProgress.status == "available",
                    )
                    .group_by(ChecklistProgress.assessment_id)
                )
            ).all()
        }
        releases = await current_releases(
            session, list({tender.id: tender for _, tender in rows}.values())
        )
        for row, tender in rows:
            release = releases.get(tender.id)
            if not opportunity(tender):
                continue
            current = (
                release is not None
                and release.id == row.release_id
                and row.fingerprint == fingerprint(profile, release, tender)
            )
            result = Result.model_validate(row.result)
            recent.append(
                AssessmentSummary(
                    tender_id=tender.id,
                    tender_title=tender.title,
                    assessment_id=row.id,
                    overall=result.overall,
                    stale=not current,
                    gaps=sum(
                        finding.status in {"not_satisfied", "information_required", "conditional"}
                        for finding in result.findings
                    ),
                    ready_documents=readiness.get(row.id, 0),
                    required_documents=len(result.checklist),
                )
            )
    upcoming = sorted(
        (
            item.tender
            for item in entries
            if item.tender.closes_at
            and item.tender.closes_at > datetime.now(UTC)
            and item.tender.status == "active"
            and item.tender.tender_type != "reverse_auction"
        ),
        key=lambda item: item.closes_at or datetime.max.replace(tzinfo=UTC),
    )
    searches = [
        _search_view(row)
        for row in await session.scalars(
            select(SavedSearch)
            .where(SavedSearch.user_id == principal.user.id)
            .order_by(SavedSearch.created_at.desc())
            .limit(8)
        )
    ]
    notices = await list_notices(session, principal.user.id, limit=5)
    unread = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
    )
    views = await session.execute(
        tender_rows()
        .join(ViewedTender, ViewedTender.tender_id == Tender.id)
        .where(ViewedTender.user_id == principal.user.id)
        .order_by(ViewedTender.viewed_at.desc(), ViewedTender.tender_id)
        .limit(8)
    )
    return Dashboard(
        profile=view(profile),
        saved=entries,
        upcoming=upcoming,
        recently_viewed=[TenderSummary.model_validate(row) for row in views.mappings()],
        recommendations=await cached_recommendations(
            session, profile, request.app.state.cache, settings
        ),
        assessments=recent,
        preparations=await preparation_summaries(session, profile),
        searches=searches,
        notices=notices,
        unread=unread or 0,
    )
