from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.accounts.profile import ProfileView
from app.accounts.schemas import Acknowledgment
from app.accounts.security import CurrentUser, Session, protect_write
from app.api.v1.endpoints.profile import view
from app.db.models.account import EligibilityAssessment, SavedTender
from app.db.models.tender import Tender
from app.eligibility.recommendations import Recommendation, recommendations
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
    saved: list[TenderSummary]
    upcoming: list[TenderSummary]
    recommendations: list[Recommendation]
    assessments: list[AssessmentSummary]


async def read_saved(session: Session, user_id: UUID, offset: int = 0) -> list[TenderSummary]:
    rows = (
        (
            await session.execute(
                tender_rows()
                .join(SavedTender, SavedTender.tender_id == Tender.id)
                .where(SavedTender.user_id == user_id)
                .order_by(SavedTender.created_at.desc(), Tender.id)
                .offset(offset)
                .limit(20)
            )
        )
        .mappings()
        .all()
    )
    return [TenderSummary.model_validate(row) for row in rows]


@router.get("/saved-tenders")
async def saved(
    principal: CurrentUser, session: Session, offset: Offset = 0
) -> list[TenderSummary]:
    return await read_saved(session, principal.user.id, offset)


@router.get("/saved-tenders/{tender_id}", response_model=dict[str, bool])
async def saved_status(
    tender_id: UUID, principal: CurrentUser, session: Session
) -> dict[str, bool]:
    await public_tender(session, tender_id)
    return {"saved": await session.get(SavedTender, (principal.user.id, tender_id)) is not None}


@router.put("/saved-tenders/{tender_id}")
async def save_tender(tender_id: UUID, principal: CurrentUser, session: Session) -> Acknowledgment:
    await public_tender(session, tender_id)
    await session.execute(
        insert(SavedTender)
        .values(tender_id=tender_id, user_id=principal.user.id)
        .on_conflict_do_nothing()
    )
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
    await session.commit()
    return Acknowledgment()


@router.get("/recommendations")
async def recommend(principal: CurrentUser, session: Session) -> list[Recommendation]:
    return await recommendations(session, await get_profile(session, principal.user.id))


@router.get("/account-dashboard")
async def dashboard(principal: CurrentUser, session: Session) -> Dashboard:
    profile = await get_profile(session, principal.user.id)
    entries = await read_saved(session, principal.user.id)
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
        from sqlalchemy import func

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
            if not release or release.id != row.release_id or not opportunity(tender):
                continue
            result = Result.model_validate(row.result)
            recent.append(
                AssessmentSummary(
                    tender_id=tender.id,
                    tender_title=tender.title,
                    assessment_id=row.id,
                    overall=result.overall,
                    stale=row.fingerprint != fingerprint(profile, release, tender),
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
            item
            for item in entries
            if item.closes_at
            and item.closes_at > datetime.now(UTC)
            and item.status == "active"
            and item.tender_type != "reverse_auction"
        ),
        key=lambda item: item.closes_at or datetime.max.replace(tzinfo=UTC),
    )
    return Dashboard(
        profile=view(profile),
        saved=entries,
        upcoming=upcoming,
        recommendations=await recommendations(session, profile),
        assessments=recent,
    )
