"""Expose the existing preparation workflow for explicitly published evidence."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select

from app.accounts.security import CurrentUser, Session, protect_write
from app.api.v1.endpoints import local_eligibility, preparation
from app.db.models.tender import Tender, TenderDocument

ROOT = "/tenders/{tender_id}/preparation"


async def published(tender_id: UUID, user: CurrentUser, session: Session) -> None:
    # Historical reports can refer to any document in this tender. Require
    # explicit publication for each source before exposing the workflow.
    docs = select(TenderDocument.id).where(TenderDocument.tender_id == tender_id)
    withheld = docs.where(
        or_(
            TenderDocument.assistant_searchable.is_(False),
            TenderDocument.processing_status == "unverified",
        )
    )
    allowed = await session.scalar(
        select(Tender.id).where(
            Tender.id == tender_id,
            Tender.catalog_visible.is_(True),
            docs.exists(),
            ~withheld.exists(),
        )
    )
    if not allowed:
        raise HTTPException(404)


router = APIRouter(
    dependencies=[Depends(protect_write), Depends(published)], tags=["bid preparation"]
)


@router.get(ROOT + "/eligibility")
async def reviewed_assessment(
    tender_id: UUID, principal: CurrentUser, session: Session
) -> dict[str, Any]:
    result = await local_eligibility.assessment(tender_id, principal, session)
    if result["review"] and result["review"]["stage"] != "reviewed":
        result["review"] = None
    return result


router.add_api_route(ROOT + "/eligibility", local_eligibility.calculate, methods=["POST"])
router.add_api_route(ROOT + "/eligibility/history", local_eligibility.history, methods=["GET"])
router.add_api_route(ROOT, preparation.collection, methods=["GET"])
router.add_api_route(ROOT, preparation.start, methods=["POST"], status_code=201)
router.add_api_route(ROOT + "/{workspace_id}", preparation.dashboard, methods=["GET"])
router.add_api_route(ROOT + "/{workspace_id}", preparation.update, methods=["PATCH"])
router.add_api_route(
    ROOT + "/{workspace_id}", preparation.remove, methods=["DELETE"], status_code=204
)
router.add_api_route(ROOT + "/{workspace_id}/history", preparation.history, methods=["GET"])
router.add_api_route(ROOT + "/{workspace_id}/report", preparation.report, methods=["GET"])
