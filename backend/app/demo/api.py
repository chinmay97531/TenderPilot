from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.routing import APIRoute

from app.api.v1.endpoints import (
    alerts,
    assistant,
    auth,
    documents,
    local_eligibility,
    preparation,
    profile,
    retrieval,
    workspace,
)
from app.api.v1.endpoints.tenders import Session
from app.demo.config import DemoSettings
from app.demo.scope import SOURCE, TENDER, isolated
from app.repositories.tenders import catalog_overview, get_tender, search_tenders
from app.schemas.tenders import CatalogOverview, TenderDetail, TenderFilters, TenderPage

NO_STORE = {"Cache-Control": "private, no-store"}
T = "/tenders/{tender_id}"
D = T + "/documents/{document_id}/{version_id}"
A = T + "/assistant"
C = A + "/conversations/{conversation_id}"
E = T + "/eligibility"
P = T + "/preparation"
W = P + "/{workspace_id}"

# Match methods independently: adding a method to an existing route must never expose it.
ALLOW = (
    (
        documents.router,
        {
            T + "/documents": "GET",
            T + "/documents/{document_id}/versions": "GET",
            D + "/pages": "GET",
            D + "/content": "GET",
        },
    ),
    (
        retrieval.router,
        {
            D + "/index": "GET",
            T + "/index/jobs": "GET",
            T + "/index/stats": "GET",
            T + "/documents/search": "POST",
        },
    ),
    (
        assistant.router,
        {
            A + "/status": "GET",
            A + "/conversations": "GET POST",
            C: "PATCH DELETE",
            C + "/messages": "GET POST",
        },
    ),
    (local_eligibility.router, {E: "GET POST", E + "/history": "GET", E + "/requirements": "GET"}),
    (
        preparation.router,
        {P: "GET POST", W: "GET PATCH DELETE", W + "/history": "GET", W + "/report": "GET"},
    ),
    (
        auth.router,
        {
            "/auth/login": "POST",
            "/auth/refresh": "POST",
            "/auth/logout": "POST",
            "/auth/me": "GET PATCH",
        },
    ),
    (profile.router, {"/business-profile": "GET PUT"}),
    (
        workspace.router,
        {
            "/saved-tenders": "GET",
            "/saved-tenders/{tender_id}": "GET PUT DELETE",
            "/recommendations": "GET",
            "/account-dashboard": "GET",
        },
    ),
    (
        alerts.router,
        {
            "/saved-searches": "GET POST",
            "/saved-searches/{search_id}": "PATCH DELETE",
            "/notification-preferences": "GET PUT",
            "/notifications": "GET",
            "/notifications/unread-count": "GET",
            "/notifications/read": "POST",
            "/notifications/{notification_id}/read": "POST",
        },
    ),
)


def mount_demo(app: FastAPI, demo: DemoSettings, *, api_prefix: str = "/api/v1") -> None:
    """Mount only the isolated demo surface. The caller must omit the regular API router."""
    demo.validate_app(app.state.settings)
    expected = ("Bearer " + demo.api_token.get_secret_value()).encode("ascii")

    async def require_demo(request: Request, response: Response) -> None:
        supplied = request.headers.getlist("authorization")
        if len(supplied) != 1 or not compare_digest(supplied[0].encode("latin1"), expected):
            raise HTTPException(404, "Not found", headers=NO_STORE)
        request.state.private_response = True
        response.headers.update(NO_STORE)
        tender = request.path_params.get("tender_id")
        if tender is not None:
            try:
                scoped = UUID(tender) == TENDER
            except ValueError:
                scoped = False
            if not scoped:
                raise HTTPException(404, "Not found", headers=NO_STORE)
        # A separate session keeps source checks outside endpoint-owned transactions.
        async with request.app.state.sessions() as session:
            if not await isolated(session):
                raise HTTPException(503, "Demo data unavailable", headers=NO_STORE)

    router = APIRouter(prefix="/demo", dependencies=[Depends(require_demo)])

    @router.get("/tenders")
    async def list_tenders(
        filters: Annotated[TenderFilters, Query()], session: Session
    ) -> TenderPage:
        if filters.source not in (None, SOURCE):
            return TenderPage(items=[], total=0, page=filters.page, page_size=filters.page_size)
        return await search_tenders(
            session, filters.model_copy(update={"source": SOURCE}), include_private=True
        )

    @router.get("/overview")
    async def overview(session: Session) -> CatalogOverview:
        return await catalog_overview(session, include_private=True, source_key=SOURCE)

    @router.get("/tenders/{tender_id}")
    async def details(tender_id: UUID, session: Session) -> TenderDetail:
        item = await get_tender(session, tender_id, include_private=True)
        if item is None or item.source_key != SOURCE:
            raise HTTPException(404, "Not found", headers=NO_STORE)
        return item

    for existing, allowed in ALLOW:
        selected = APIRouter()
        for route in existing.routes:
            if (
                isinstance(route, APIRoute)
                and route.path in allowed
                and route.methods
                and route.methods <= set(allowed[route.path].split())
            ):
                selected.routes.append(route)
        router.include_router(selected, include_in_schema=False)
    app.include_router(router, prefix=api_prefix, include_in_schema=False)
