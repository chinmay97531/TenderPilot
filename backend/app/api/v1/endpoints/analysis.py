from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from app.ai.provider import AnalysisError
from app.ai.repository import enqueue, info, metrics, overview, snapshot
from app.ai.schemas import AnalysisInfo, AnalysisOverview, UsageMetrics
from app.api.v1.endpoints.tenders import Session
from app.db.models.analysis import TenderAnalysis

router = APIRouter()


def fail(error: AnalysisError) -> HTTPException:
    status = 404 if error.code == "tender_not_found" else 409
    return HTTPException(status, error.code, headers={"Cache-Control": "private, no-store"})


@router.get("/tenders/{tender_id}/analysis")
async def read_analysis(
    request: Request,
    tender_id: UUID,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
    details: bool = True,
) -> AnalysisOverview:
    try:
        snap = await snapshot(session, tender_id, request.app.state.settings)
    except AnalysisError as exc:
        raise fail(exc) from None
    return await overview(session, snap, offset, include_result=details)


@router.post("/tenders/{tender_id}/analysis", status_code=202)
async def request_analysis(
    request: Request,
    tender_id: UUID,
    session: Session,
    retry: bool = False,
) -> AnalysisInfo:
    try:
        async with session.begin():
            job = await enqueue(session, request.app.state.settings, tender_id, retry=retry)
            return info(job)
    except AnalysisError as exc:
        raise fail(exc) from None


@router.get("/tenders/{tender_id}/analysis/{analysis_id}")
async def analysis_version(
    request: Request,
    tender_id: UUID,
    analysis_id: UUID,
    session: Session,
) -> AnalysisInfo:
    row = await session.get(TenderAnalysis, analysis_id)
    if row is None or row.tender_id != tender_id:
        raise HTTPException(404)
    snap = await snapshot(session, tender_id, request.app.state.settings)
    return info(row, stale=row.fingerprint != snap.signature, include_result=True)


@router.get("/analysis-metrics")
async def analysis_metrics(request: Request, session: Session) -> UsageMetrics:
    return await metrics(session, request.app.state.settings)
