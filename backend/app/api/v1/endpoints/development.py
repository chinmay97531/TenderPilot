import re
from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.v1.endpoints import (
    analysis,
    assistant,
    documents,
    local_eligibility,
    preparation,
    retrieval,
)
from app.api.v1.endpoints.tenders import Session
from app.core.config import Settings
from app.repositories.ingestion import read_source_monitor
from app.repositories.tenders import catalog_overview, get_tender, search_tenders
from app.schemas.development import SourceMonitor
from app.schemas.tenders import CatalogOverview, TenderDetail, TenderFilters, TenderPage
from app.services.gem_documents import enabled, retry_failed, source_state
from app.services.serverless_ingestion import run_cycle

LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?", re.ASCII)
NO_STORE = {"Cache-Control": "private, no-store"}
bearer = HTTPBearer(auto_error=False)


def require_local_catalog(
    request: Request,
    response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> None:
    settings: Settings = request.app.state.settings
    if (
        settings.app_env != "development"
        or not settings.dev_catalog_enabled
        or not request.client
        or request.client.host not in {"127.0.0.1", "::1"}
        or not LOCAL_HOST.fullmatch(request.headers.get("host", ""))
    ):
        raise HTTPException(404, "Not found", headers=NO_STORE)
    token = settings.dev_catalog_token
    if (
        token is None
        or credentials is None
        or not re.fullmatch(r"[a-f0-9]{64}", credentials.credentials)
        or not compare_digest(credentials.credentials, token.get_secret_value())
    ):
        raise HTTPException(
            401, "Authorization required", headers={"WWW-Authenticate": "Bearer", **NO_STORE}
        )
    response.headers.update(NO_STORE)


router = APIRouter(
    prefix="/development", tags=["local development"], dependencies=[Depends(require_local_catalog)]
)
router.include_router(documents.router)
router.include_router(analysis.router)
router.include_router(retrieval.router)
router.include_router(assistant.router)
router.include_router(local_eligibility.router)
router.include_router(preparation.router)


@router.get("/tenders")
async def list_tenders(filters: Annotated[TenderFilters, Query()], session: Session) -> TenderPage:
    return await search_tenders(session, filters, include_private=True)


@router.get("/overview")
async def overview(session: Session) -> CatalogOverview:
    return await catalog_overview(session, include_private=True)


@router.get("/tenders/{tender_id}")
async def tender_details(tender_id: UUID, session: Session) -> TenderDetail:
    tender = await get_tender(session, tender_id, include_private=True)
    if tender is None:
        raise HTTPException(404, "Tender not found", headers=NO_STORE)
    return tender


@router.get("/ingestion")
async def ingestion(
    session: Session,
    page: Annotated[int, Query(ge=1, le=5000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SourceMonitor:
    return await read_source_monitor(session, page, page_size)


@router.post("/document-acquisition-retry")
async def retry_acquisition(
    request: Request,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
    action: Literal["retry", "pause", "resume"] = "retry",
) -> dict[str, int]:
    if not enabled(request.app.state.settings):
        raise HTTPException(409, "Document acquisition is disabled", headers=NO_STORE)
    if action == "retry":
        queued = await retry_failed(session, limit, settings=request.app.state.settings)
    else:
        state = await source_state(session)
        if state.pause_code not in (None, "operator_paused"):
            raise HTTPException(
                409, "Review the source restriction before resuming", headers=NO_STORE
            )
        state.pause_code = "operator_paused" if action == "pause" else None
        queued = 0
    await session.commit()
    return {"queued": queued}


@router.post("/ingestion-run")
async def development_ingestion_run(request: Request) -> dict[str, object]:
    settings: Settings = request.app.state.settings
    result = await run_cycle(settings, trigger="development")
    if result.get("status") == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result
