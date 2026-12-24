"""Persist reservations before issuing any budgeted GeM HTTP request."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentAcquisitionState
from app.integrations.tenders.gem import SOURCE_KEY
from app.integrations.tenders.gem_http import ProbeError

WINDOW_SECONDS = 14_400
SERVERLESS_LEASE_SECONDS = 320
SESSION_PAUSES = frozenset({"missing_csrf", "ambiguous_csrf"})


class Batch(BaseModel):
    window: int = -1
    documents: set[str] = Field(default_factory=set)
    reserved_bytes: int = 0
    requests: int = 0
    stored: int = 0
    duplicates: int = 0


class GeMProgress(BaseModel):
    batch: Batch = Field(default_factory=Batch)
    previous_batch: Batch | None = None
    day: str = ""
    daily_requests: int = 0
    total_requests: int = 0
    last_request: AwareDatetime | None = None
    last_download_attempt: AwareDatetime | None = None
    last_download: AwareDatetime | None = None
    last_indexed: AwareDatetime | None = None
    last_coordinated: AwareDatetime | None = None
    serverless_lease_owner: str | None = None
    serverless_lease_until: AwareDatetime | None = None
    last_serverless_run: dict[str, Any] | None = None

    def holds_lease(self, owner: str, now: datetime) -> bool:
        return (
            self.serverless_lease_owner == owner
            and self.serverless_lease_until is not None
            and self.serverless_lease_until > now
        )


def window_number(now: datetime) -> int:
    return int(now.timestamp()) // WINDOW_SECONDS


async def locked_state(session: AsyncSession) -> DocumentAcquisitionState:
    await session.execute(
        insert(DocumentAcquisitionState).values(source_key=SOURCE_KEY).on_conflict_do_nothing()
    )
    state = await session.get(DocumentAcquisitionState, SOURCE_KEY, with_for_update=True)
    assert state is not None
    return state


async def reserve(
    engine: AsyncEngine,
    settings: Settings,
    *,
    document: str | None = None,
    session_probe_owner: str | None = None,
) -> None:
    if not settings.gem_remote_enabled or not settings.gem_budget_ready:
        raise ProbeError("GeM source limits are not configured.", code="source_limits_required")
    while True:
        async with AsyncSession(engine) as session, session.begin():
            state = await locked_state(session)
            progress = GeMProgress.model_validate(state.coordination)
            now = datetime.now(UTC)
            if session_probe_owner is not None:
                if (
                    document is not None
                    or not session_probe_owner.startswith("resume-gem:")
                    or not progress.holds_lease(session_probe_owner, now)
                    or state.pause_code not in SESSION_PAUSES
                ):
                    raise ProbeError("GeM session check no longer permitted.", code="source_paused")
            elif state.pause_code:
                raise ProbeError("GeM is paused.", code="source_paused")
            if state.next_request_at and state.next_request_at > now:
                raise ProbeError(
                    "GeM cooldown has not elapsed.",
                    code="retry_not_before",
                    retry_after=state.next_request_at,
                )
            day = now.date().isoformat()
            if progress.day != day:
                progress.day, progress.daily_requests = day, 0
            if progress.daily_requests >= settings.gem_approved_requests_per_day:
                raise ProbeError("Daily GeM request budget reached.", code="daily_request_budget")
            window = window_number(now)
            if progress.batch.window != window:
                if progress.batch.window >= 0:
                    progress.previous_batch = progress.batch
                progress.batch = Batch(window=window)
            batch = progress.batch
            if (
                document
                and document not in batch.documents
                and len(batch.documents) >= settings.gem_document_limit
            ):
                raise ProbeError("GeM document budget reached.", code="batch_document_budget")
            if (
                document
                and batch.reserved_bytes + settings.document_max_bytes
                > settings.gem_max_batch_bytes
            ):
                raise ProbeError("GeM byte budget reached.", code="batch_byte_budget")

            delay = max(
                settings.gem_approved_request_delay_seconds,
                settings.gem_document_request_delay_seconds,
            )
            retry = (
                (progress.last_request + timedelta(seconds=delay) - now).total_seconds()
                if progress.last_request
                else 0
            )
            if retry <= 0:
                if document:
                    progress.last_download_attempt = now
                    state.download_requests += 1
                    batch.documents.add(document)
                    batch.reserved_bytes += settings.document_max_bytes
                batch.requests += 1
                progress.daily_requests += 1
                progress.total_requests += 1
                progress.last_request = now
                state.coordination = progress.model_dump(mode="json")
                return
        await asyncio.sleep(retry)
