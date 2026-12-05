"""Preview-gated, account-owned preparation APIs."""

import json
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.accounts.security import CurrentUser, Session, protect_write, rate_limit
from app.db.models.preparation import PreparationHistory, PreparationWorkspace
from app.eligibility.private_review import tender_for
from app.eligibility.repository import get_profile
from app.preparation import service
from app.preparation.schemas import WorkspaceView

router = APIRouter(dependencies=[Depends(protect_write)], tags=["bid preparation"])
ROOT = "/tenders/{tender_id}/preparation"
Offset = Annotated[int, Query(ge=0, le=5000)]
Version = Annotated[int, Query(ge=1)]
Change = Annotated[service.Change, Field(discriminator="operation")]


class Summary(BaseModel):
    id: UUID
    tender_id: UUID
    title: str
    updated_at: datetime
    archived_at: datetime | None


class Collection(BaseModel):
    has_profile: bool
    can_start: bool
    active: WorkspaceView | None
    archived: list[Summary]
    deadline_passed: bool


def summary(row: PreparationWorkspace) -> Summary:
    return Summary(
        id=row.id,
        tender_id=row.tender_id,
        title=row.plan["title"],
        updated_at=row.updated_at,
        archived_at=row.archived_at,
    )


@router.get("/preparation")
async def workspaces(principal: CurrentUser, session: Session, offset: Offset = 0) -> list[Summary]:
    profile = await get_profile(session, principal.user.id)
    if not profile:
        return []
    rows = await session.scalars(
        select(PreparationWorkspace)
        .where(PreparationWorkspace.profile_id == profile.id)
        .order_by(PreparationWorkspace.updated_at.desc(), PreparationWorkspace.id)
        .offset(offset)
        .limit(25)
    )
    return [summary(row) for row in rows]


@router.get(ROOT)
async def collection(
    tender_id: UUID,
    principal: CurrentUser,
    session: Session,
    offset: Offset = 0,
) -> Collection:
    tender = await tender_for(session, tender_id)
    passed = tender.closes_at is not None and tender.closes_at <= datetime.now(UTC)
    profile = await get_profile(session, principal.user.id)
    if not profile:
        return Collection(
            has_profile=False,
            can_start=False,
            active=None,
            archived=[],
            deadline_passed=passed,
        )
    state = await service.current(session, tender, profile)
    query = select(PreparationWorkspace).where(
        PreparationWorkspace.profile_id == profile.id,
        PreparationWorkspace.tender_id == tender_id,
    )
    active = await session.scalar(query.where(PreparationWorkspace.archived_at.is_(None)))
    archived = await session.scalars(
        query.where(PreparationWorkspace.archived_at.is_not(None))
        .order_by(PreparationWorkspace.updated_at.desc(), PreparationWorkspace.id)
        .offset(offset)
        .limit(25)
    )
    return Collection(
        has_profile=True,
        can_start=state.assessment is not None and not passed,
        deadline_passed=passed,
        active=await service.summarize(session, active, state) if active else None,
        archived=[summary(item) for item in archived],
    )


@router.post(ROOT, status_code=201)
async def start(
    tender_id: UUID,
    request: Request,
    response: Response,
    principal: CurrentUser,
    session: Session,
) -> WorkspaceView:
    await rate_limit(request, "prep-start", str(principal.user.id), count=12)
    row, state, created = await service.create(session, principal.user.id, tender_id)
    view = await service.summarize(session, row, state)
    await session.commit()
    if not created:
        response.status_code = 200
    return view


async def get_dashboard(
    tender_id: UUID,
    workspace_id: UUID,
    principal: CurrentUser,
    session: Session,
) -> WorkspaceView:
    profile = await service.owned_profile(session, principal.user.id)
    row = await service.owned(session, profile, tender_id, workspace_id)
    tender = await tender_for(session, tender_id)
    return await service.summarize(session, row, await service.current(session, tender, profile))


@router.get(ROOT + "/{workspace_id}")
async def dashboard(
    tender_id: UUID,
    workspace_id: UUID,
    principal: CurrentUser,
    session: Session,
) -> WorkspaceView:
    return await get_dashboard(tender_id, workspace_id, principal, session)


@router.patch(ROOT + "/{workspace_id}")
async def update(
    tender_id: UUID,
    workspace_id: UUID,
    body: Change,
    request: Request,
    principal: CurrentUser,
    session: Session,
) -> WorkspaceView:
    await rate_limit(request, "prep-update", str(principal.user.id), count=60)
    result = await service.update(session, principal.user.id, tender_id, workspace_id, body)
    await session.commit()
    return result


@router.get(ROOT + "/{workspace_id}/history")
async def history(
    tender_id: UUID,
    workspace_id: UUID,
    principal: CurrentUser,
    session: Session,
    offset: Offset = 0,
    version: Version | None = None,
) -> JSONResponse:
    profile = await service.owned_profile(session, principal.user.id)
    row = await service.owned(session, profile, tender_id, workspace_id)
    query = select(PreparationHistory).where(PreparationHistory.workspace_id == row.id)
    if version is not None:
        snapshot = await session.scalar(query.where(PreparationHistory.version == version))
        if snapshot is None:
            raise HTTPException(404, "Preparation history unavailable")
        return JSONResponse(
            {
                "version": snapshot.version,
                "captured_at": snapshot.created_at.isoformat(),
                "review_id": str(snapshot.review_id),
                "assessment_id": str(snapshot.assessment_id),
                "plan": snapshot.plan,
            },
            headers={"Cache-Control": "private, no-store"},
        )
    rows = await session.scalars(
        query.order_by(PreparationHistory.version.desc()).offset(offset).limit(15)
    )
    return JSONResponse(
        [{"version": item.version, "captured_at": item.created_at.isoformat()} for item in rows],
        headers={"Cache-Control": "private, no-store"},
    )


@router.get(ROOT + "/{workspace_id}/report")
async def report(
    tender_id: UUID,
    workspace_id: UUID,
    request: Request,
    principal: CurrentUser,
    session: Session,
) -> Response:
    await rate_limit(request, "prep-report", str(principal.user.id), count=15)
    result = await get_dashboard(tender_id, workspace_id, principal, session)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "notice": "Personal preparation report. Progress and evidence are self-declared.",
        "workspace": result.model_dump(mode="json"),
    }
    return Response(
        json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="tenderpilot-preparation.json"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(ROOT + "/{workspace_id}", status_code=204)
async def remove(
    tender_id: UUID,
    workspace_id: UUID,
    version: Version,
    request: Request,
    principal: CurrentUser,
    session: Session,
) -> Response:
    await rate_limit(request, "prep-remove", str(principal.user.id), count=8)
    profile = await service.owned_profile(session, principal.user.id, write=True)
    row = await service.owned(session, profile, tender_id, workspace_id, write=True)
    if row.archived_at is None or row.version != version:
        raise HTTPException(409, "Archive the current workspace before deleting it")
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)
