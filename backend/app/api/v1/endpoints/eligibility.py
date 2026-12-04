from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.accounts.schemas import Acknowledgment
from app.accounts.security import CurrentUser, Session, protect_write, rate_limit, reject
from app.db.models.account import ChecklistProgress, EligibilityAssessment
from app.eligibility.repository import (
    assessment_view,
    create_assessment,
    current_release,
    fingerprint,
    get_profile,
    opportunity,
    public_tender,
    recent_assessment,
)
from app.eligibility.rules import ChecklistUpdate, Result

router = APIRouter(tags=["eligibility"], dependencies=[Depends(protect_write)])


class AssessmentView(BaseModel):
    id: UUID
    profile_version: int
    release_revision: int
    created_at: datetime
    stale: bool
    result: Result


class EligibilityView(BaseModel):
    status: Literal["ready", "closed_or_restricted", "profile_required", "evidence_unavailable"]
    assessment: AssessmentView | None = None


class AssessmentVersion(BaseModel):
    model_config = {"from_attributes": True}

    id: UUID
    created_at: datetime
    profile_version: int


@router.post("/tenders/{tender_id}/eligibility", response_model=AssessmentView)
async def evaluate(
    tender_id: UUID, request: Request, principal: CurrentUser, session: Session
) -> dict[str, Any]:
    await rate_limit(request, "assess", str(principal.user.id), count=30)
    row, tender, release, profile = await create_assessment(session, principal.user.id, tender_id)
    result = await assessment_view(session, row, release, tender, profile)
    await session.commit()
    return result


@router.get("/tenders/{tender_id}/eligibility")
async def assessment(
    tender_id: UUID,
    principal: CurrentUser,
    session: Session,
    assessment_id: UUID | None = None,
) -> EligibilityView:
    tender = await public_tender(session, tender_id)
    release = await current_release(session, tender)
    profile = await get_profile(session, principal.user.id)
    if assessment_id is not None and (profile is None or release is None):
        raise reject(404)
    if not opportunity(tender):
        return EligibilityView(status="closed_or_restricted")
    if not profile:
        return EligibilityView(status="profile_required")
    if not release:
        return EligibilityView(status="evidence_unavailable")
    row = await recent_assessment(session, profile.id, tender.id, release.id, assessment_id)
    if row is None and assessment_id is not None:
        raise reject(404)
    return EligibilityView(
        status="ready",
        assessment=AssessmentView.model_validate(
            await assessment_view(session, row, release, tender, profile)
        )
        if row
        else None,
    )


@router.get("/tenders/{tender_id}/eligibility/history")
async def history(
    tender_id: UUID,
    principal: CurrentUser,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> list[AssessmentVersion]:
    tender = await public_tender(session, tender_id)
    release = await current_release(session, tender)
    profile = await get_profile(session, principal.user.id)
    if not release or not profile or not opportunity(tender):
        return []
    rows = await session.scalars(
        select(EligibilityAssessment)
        .where(
            EligibilityAssessment.profile_id == profile.id,
            EligibilityAssessment.tender_id == tender.id,
            EligibilityAssessment.release_id == release.id,
        )
        .order_by(EligibilityAssessment.created_at.desc())
        .offset(offset)
        .limit(20)
    )
    return [AssessmentVersion.model_validate(row) for row in rows]


@router.patch("/tenders/{tender_id}/eligibility/{assessment_id}/checklist/{item_id}")
async def checklist(
    tender_id: UUID,
    assessment_id: UUID,
    item_id: str,
    body: ChecklistUpdate,
    principal: CurrentUser,
    session: Session,
) -> Acknowledgment:
    tender = await public_tender(session, tender_id)
    profile = await get_profile(session, principal.user.id, lock=True)
    release = await current_release(session, tender)
    if profile is None or release is None:
        raise reject(404)
    row = await recent_assessment(session, profile.id, tender.id, release.id, assessment_id)
    if row is None:
        raise reject(404)
    if row.fingerprint != fingerprint(profile, release, tender):
        raise reject(409)
    result = Result.model_validate(row.result)
    if not any(item.id == item_id for item in result.checklist):
        raise reject(404)
    await session.execute(
        insert(ChecklistProgress)
        .values(
            assessment_id=row.id,
            item_id=item_id,
            status=body.status,
            notes=body.notes,
        )
        .on_conflict_do_update(
            index_elements=["assessment_id", "item_id"],
            set_={"status": body.status, "notes": body.notes},
        )
    )
    await session.commit()
    return Acknowledgment()
