"""Cron and administrator entrypoints for bounded serverless ingestion cycles."""

from secrets import compare_digest
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.accounts.security import CurrentUser, Session, configuration, protect_write
from app.core.config import Settings
from app.services.serverless_ingestion import (
    pause_embeddings,
    read_status,
    resume_embeddings,
    resume_gem,
    run_cycle,
    run_embed_cycle,
)

router = APIRouter(tags=["ingestion operations"])
admin_router = APIRouter(
    prefix="/admin/ingestion",
    tags=["ingestion administration"],
    dependencies=[Depends(protect_write)],
)
bearer = HTTPBearer(auto_error=False)
NO_STORE = {"Cache-Control": "private, no-store"}


def require_cron_secret(
    request: Request,
    response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Settings:
    settings: Settings = request.app.state.settings
    response.headers.update(NO_STORE)
    expected = settings.cron_secret.get_secret_value() if settings.cron_secret else ""
    provided = (
        credentials.credentials
        if credentials is not None and credentials.scheme.lower() == "bearer"
        else ""
    )
    if not expected or not provided or not compare_digest(provided, expected):
        raise HTTPException(401, headers=NO_STORE)
    return settings


def require_admin(principal: CurrentUser) -> UUID:
    if principal.user.role != "admin":
        raise HTTPException(403, headers=NO_STORE)
    return principal.user.id


@router.get("/internal/ingestion/run")
async def cron_run(
    settings: Annotated[Settings, Depends(require_cron_secret)],
) -> dict[str, Any]:
    result = await run_cycle(settings, trigger="cron")
    if result.get("status") == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result


@admin_router.get("/status")
async def admin_status(
    request: Request,
    session: Session,
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    return await read_status(session, settings, request.app.state.cache)


@admin_router.post("/run")
async def admin_run(
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    result = await run_cycle(settings, trigger="admin")
    if result.get("status") == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result


@admin_router.post("/documents/{operation}")
async def admin_recover(
    operation: Literal["backfill", "retry", "fetch"],
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    result = await run_cycle(settings, trigger="admin", mode=operation)
    if result.get("status") == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result


@admin_router.post("/embed")
async def admin_embed(
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    result = await run_embed_cycle(settings, trigger="admin")
    if result.get("status") == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result


@admin_router.post("/pause-embeddings")
async def admin_pause_embeddings(
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    return await pause_embeddings(settings)


@admin_router.post("/resume-embeddings")
async def admin_resume_embeddings(
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, Any]:
    return await resume_embeddings(settings)


@admin_router.post("/resume-gem")
async def admin_resume_gem(
    response: Response,
    _: Annotated[UUID, Depends(require_admin)],
    settings: Annotated[Settings, Depends(configuration)],
) -> dict[str, str]:
    response.headers.update(NO_STORE)
    result = await resume_gem(settings)
    if result["status"] == "lease_conflict":
        raise HTTPException(409, detail=result, headers=NO_STORE)
    return result
