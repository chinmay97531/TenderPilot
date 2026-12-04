from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.repositories.tenders import catalog_overview, get_tender, search_tenders
from app.schemas.tenders import CatalogOverview, TenderDetail, TenderFilters, TenderPage

router = APIRouter(prefix="/tenders", tags=["tenders"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def list_tenders(filters: Annotated[TenderFilters, Query()], session: Session) -> TenderPage:
    return await search_tenders(session, filters)


@router.get("/overview")
async def overview(session: Session) -> CatalogOverview:
    return await catalog_overview(session)


@router.get("/{tender_id}", responses={404: {"description": "Tender not found"}})
async def tender_details(tender_id: UUID, session: Session) -> TenderDetail:
    tender = await get_tender(session, tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender
