from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.accounts.security import CurrentUser, Session, protect_write, reject
from app.alerts.schemas import (
    NotificationPreferences,
    NotificationView,
    SavedSearchPatch,
    SavedSearchView,
    SavedSearchWrite,
    UnreadCount,
)
from app.alerts.spec import SAVED_SEARCH_LIMIT
from app.db.models.alerts import Notification, NotificationPreference, SavedSearch

router = APIRouter(tags=["account alerts"], dependencies=[Depends(protect_write)])
Offset = Annotated[int, Query(ge=0, le=5000)]


def _search_view(row: SavedSearch) -> SavedSearchView:
    return SavedSearchView.model_validate(row, from_attributes=True)


def _notice(row: Notification) -> NotificationView:
    return NotificationView.model_validate(row, from_attributes=True)


@router.get("/saved-searches")
async def saved_searches(principal: CurrentUser, session: Session) -> list[SavedSearchView]:
    rows = await session.scalars(
        select(SavedSearch)
        .where(SavedSearch.user_id == principal.user.id)
        .order_by(SavedSearch.created_at.desc(), SavedSearch.id)
    )
    return [_search_view(row) for row in rows]


@router.post("/saved-searches", status_code=201)
async def create_search(
    body: SavedSearchWrite, principal: CurrentUser, session: Session
) -> SavedSearchView:
    count = await session.scalar(
        select(func.count())
        .select_from(SavedSearch)
        .where(SavedSearch.user_id == principal.user.id)
    )
    if count is not None and count >= SAVED_SEARCH_LIMIT:
        raise reject(409)
    row = SavedSearch(
        user_id=principal.user.id,
        name=body.name,
        enabled=body.enabled,
        notify=body.notify,
        filters=body.filters.model_dump(mode="json"),
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise reject(409) from None
    await session.refresh(row)
    return _search_view(row)


@router.patch("/saved-searches/{search_id}")
async def update_search(
    search_id: UUID, body: SavedSearchPatch, principal: CurrentUser, session: Session
) -> SavedSearchView:
    row = await session.get(SavedSearch, search_id)
    if row is None or row.user_id != principal.user.id:
        raise reject(404)
    if body.name is not None:
        row.name = body.name
    if body.enabled is not None:
        row.enabled = body.enabled
    if body.notify is not None:
        row.notify = body.notify
    if body.filters is not None:
        stored = SavedSearchWrite(name=row.name, filters=body.filters)
        row.filters = stored.filters.model_dump(mode="json")
    row.updated_at = datetime.now(UTC)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise reject(409) from None
    await session.refresh(row)
    return _search_view(row)


@router.delete("/saved-searches/{search_id}", status_code=204)
async def delete_search(search_id: UUID, principal: CurrentUser, session: Session) -> Response:
    row = await session.get(SavedSearch, search_id)
    if row is None or row.user_id != principal.user.id:
        raise reject(404)
    await session.delete(row)
    await session.commit()
    return Response(status_code=204)


@router.get("/notification-preferences")
async def read_preferences(principal: CurrentUser, session: Session) -> NotificationPreferences:
    row = await session.get(NotificationPreference, principal.user.id)
    if row is None:
        return NotificationPreferences()
    return NotificationPreferences(reminder_days=row.reminder_days, enabled_types=row.enabled_types)


@router.put("/notification-preferences")
async def write_preferences(
    body: NotificationPreferences, principal: CurrentUser, session: Session
) -> NotificationPreferences:
    row = await session.get(NotificationPreference, principal.user.id)
    if row is None:
        row = NotificationPreference(
            user_id=principal.user.id,
            reminder_days=body.reminder_days,
            enabled_types=body.enabled_types,
        )
        session.add(row)
    else:
        row.reminder_days = body.reminder_days
        row.enabled_types = body.enabled_types
        row.updated_at = datetime.now(UTC)
    await session.commit()
    return body


@router.get("/notifications")
async def notifications(
    principal: CurrentUser, session: Session, offset: Offset = 0
) -> list[NotificationView]:
    rows = await session.scalars(
        select(Notification)
        .where(Notification.user_id == principal.user.id)
        .order_by(Notification.created_at.desc(), Notification.id)
        .offset(offset)
        .limit(20)
    )
    return [_notice(row) for row in rows]


@router.get("/notifications/unread-count")
async def unread(principal: CurrentUser, session: Session) -> UnreadCount:
    count = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
    )
    return UnreadCount(unread=count or 0)


@router.post("/notifications/read")
async def read_all(principal: CurrentUser, session: Session) -> UnreadCount:
    await session.execute(
        update(Notification)
        .where(Notification.user_id == principal.user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await session.commit()
    return UnreadCount(unread=0)


@router.post("/notifications/{notification_id}/read")
async def read_one(
    notification_id: UUID, principal: CurrentUser, session: Session
) -> NotificationView:
    row = await session.get(Notification, notification_id)
    if row is None or row.user_id != principal.user.id:
        raise reject(404)
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        await session.commit()
        await session.refresh(row)
    return _notice(row)
