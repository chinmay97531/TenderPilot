"""One bounded GeM listing run using the existing page ingestion service."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import DateTime, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentAcquisitionState
from app.db.models.tender import IngestionJob, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, PAGE_SIZE, GemConnector
from app.integrations.tenders.gem_http import LISTING_QUERY, ProbeError, retry_deadline
from app.integrations.tenders.source import ObservedPage
from app.services.gem_budget import locked_state, reserve
from app.services.source_ingestion import ConnectorCheckpoint, connector_pages, ingest

LOCK = "hashtext('tenderpilot:gem-bounded-ingestion')"
TRANSIENT = {
    "connect_timeout",
    "read_timeout",
    "write_timeout",
    "pool_timeout",
    "timeout",
    "network",
    "dns_error",
    "unavailable",
    "rate_limited",
}


class GemRunOptions(BaseModel):
    max_pages: int = Field(default=2, ge=1, le=10)
    start_page: int = Field(default=1, ge=1, le=2_147_483_647)
    max_records: int = Field(default=100, ge=PAGE_SIZE, le=100)
    request_delay: float = Field(default=2, ge=0, allow_inf_nan=False)
    dry_run: bool = False
    resume: UUID | None = None
    stream: str | None = None


@dataclass
class Fetched:
    pages: int = 0
    records: int = 0

    async def track(
        self, pages: AsyncGenerator[ObservedPage, None]
    ) -> AsyncGenerator[ObservedPage, None]:
        async with aclosing(pages):
            async for page in pages:
                self.pages += 1
                self.records += len(page.page.records)
                yield page


@dataclass
class GemReport:
    status: str = "succeeded"
    error: str | None = None
    transport_detail: str | None = None
    dry_run: bool = False
    run_id: UUID | None = None
    pages_fetched: int = 0
    records_fetched: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    discovered: int = 0
    already_stored: int = 0
    unverified: int = 0
    duplicates: int = 0
    stale: int = 0
    request_failures: int = 0
    requests: int = 0
    execution_seconds: float = 0
    average_request_seconds: float | None = None
    last_successful_page: int | None = None
    next_page: int | None = None
    retry_not_before: datetime | None = None


async def check_listing_access(connection: AsyncConnection) -> None:
    now = datetime.now(UTC)
    cooldown = await connection.scalar(
        select(
            func.max(
                cast(
                    IngestionJob.connector_checkpoint["retry_not_before"].astext,
                    DateTime(timezone=True),
                )
            )
        ).where(IngestionJob.source_key == GEM.code)
    )
    if cooldown is not None and cooldown > now:
        raise ProbeError(
            "GeM Retry-After has not elapsed.",
            code="retry_not_before",
            retry_after=cooldown,
        )
    enabled = await connection.scalar(
        select(TenderSource.enabled).where(TenderSource.key == GEM.code)
    )
    if enabled is False:
        raise ProbeError("Ingestion is disabled for this source.", code="source_disabled")


async def prepare_checkpoint(
    connection: AsyncConnection, options: GemRunOptions, query: str = LISTING_QUERY
) -> ConnectorCheckpoint:
    await check_listing_access(connection)
    now = datetime.now(UTC)
    if options.resume is None:
        return ConnectorCheckpoint(
            query=query,
            observed_at=now,
            stream=options.stream,
            next_page=options.start_page,
        )

    saved = await connection.scalar(
        select(IngestionJob.connector_checkpoint).where(
            IngestionJob.id == options.resume,
            IngestionJob.source_key == GEM.code,
        )
    )
    if saved is None:
        raise ProbeError("No GeM checkpoint for this run ID.", code="checkpoint_not_found")
    try:
        checkpoint = ConnectorCheckpoint.model_validate(saved)
    except ValidationError:
        raise ProbeError("The GeM checkpoint is invalid.", code="invalid_checkpoint") from None
    if checkpoint.query != query:
        raise ProbeError("The saved listing query has changed.", code="checkpoint_query_changed")
    if checkpoint.next_page is None:
        raise ProbeError("The saved listing reached its last page.", code="checkpoint_complete")
    return checkpoint.model_copy(
        update={
            "resumed_from": options.resume,
            "retry_not_before": None,
            "transport_detail": None,
            "discovered": 0,
            "already_stored": 0,
            "unverified": 0,
            "duplicates": 0,
            "stale": 0,
        }
    )


async def validate_pages(
    connector: GemConnector,
    pages: AsyncGenerator[ObservedPage, None],
    report: GemReport,
) -> None:
    seen = set()
    async with aclosing(pages):
        async for observed in pages:
            for obj in observed.page.records:
                try:
                    record = connector.normalize(obj)
                except (ProbeError, ValidationError, ValueError, OverflowError):
                    report.invalid_records += 1
                    continue
                report.valid_records += 1
                report.duplicates += int(record.external_id in seen)
                seen.add(record.external_id)
            report.last_successful_page = observed.page_number
            report.next_page = observed.page.next_page
    if report.invalid_records:
        report.error = "invalid_records"


async def record_pause(engine: AsyncEngine, report: GemReport) -> None:
    restricted = report.error in {
        "access_restricted",
        "missing_csrf",
        "ambiguous_csrf",
        "session_expired",
    }
    deadline = report.retry_not_before
    if report.error == "rate_limited" and deadline is None:
        deadline = datetime.now(UTC) + timedelta(seconds=60)
    transient = report.error in TRANSIENT and report.run_id is not None
    if restricted or deadline or transient:
        async with AsyncSession(engine) as session, session.begin():
            if transient:
                # One normal retry on a later invocation, then shared exponential
                # cooldown. Do not sleep inside a serverless request or replay a POST.
                previous = await session.scalars(
                    select(IngestionJob.error_code)
                    .where(
                        IngestionJob.source_key == GEM.code,
                        IngestionJob.id != report.run_id,
                        IngestionJob.status != "running",
                        IngestionJob.connector_checkpoint.is_not(None),
                    )
                    .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
                    .limit(6)
                )
                for index, code in enumerate(previous):
                    if code not in TRANSIENT:
                        break
                    cooldown = datetime.now(UTC) + timedelta(seconds=min(900, 30 * 2**index))
                    deadline = max(deadline or cooldown, cooldown)
            if not restricted and not deadline:
                return
            state = await locked_state(session)
            if restricted:
                state.pause_code = report.error
            if deadline:
                state.next_request_at = max(state.next_request_at or deadline, deadline)
                report.retry_not_before = state.next_request_at


async def run_gem(
    settings: Settings,
    connector: GemConnector,
    options: GemRunOptions,
) -> GemReport:
    if not settings.gem_remote_enabled:
        return GemReport(status="failed", error="fetch_disabled", dry_run=options.dry_run)
    began = perf_counter()
    engine = create_database_engine(settings)
    if connector.transport is None and not settings.gem_budget_ready:
        await engine.dispose()
        return GemReport(status="failed", error="source_limits_required", dry_run=options.dry_run)

    async def reserve_listing() -> None:
        await reserve(engine, settings)

    if settings.gem_budget_ready:
        connector.reserve_request = reserve_listing
    fetched = Fetched()
    report = GemReport(dry_run=options.dry_run)
    try:
        # Transaction-scoped locks work through Neon transaction pooling. Keep this
        # transaction open while the ingestion service commits each page separately.
        async with engine.begin() as connection:
            if not await connection.scalar(text(f"SELECT pg_try_advisory_xact_lock({LOCK})")):
                raise ProbeError("Another bounded GeM run is active.", code="run_in_progress")
            now = datetime.now(UTC)
            state = DocumentAcquisitionState.__table__
            pause = (
                await connection.execute(
                    select(state.c.pause_code, state.c.next_request_at).where(
                        state.c.source_key == GEM.code
                    )
                )
            ).first()
            if pause and (
                pause.pause_code or (pause.next_request_at and pause.next_request_at > now)
            ):
                return GemReport(
                    status="failed",
                    error="source_paused" if pause.pause_code else "retry_not_before",
                    retry_not_before=pause.next_request_at,
                    dry_run=options.dry_run,
                )
            checkpoint = await prepare_checkpoint(
                connection, options, connector.filters.checkpoint_key()
            )
            assert checkpoint.next_page is not None
            report.last_successful_page = checkpoint.last_successful_page
            report.next_page = checkpoint.next_page
            pages = fetched.track(
                connector_pages(
                    connector,
                    options.max_pages,
                    start_page=checkpoint.next_page,
                    observed_at=checkpoint.observed_at,
                    max_records=options.max_records,
                    page_size=PAGE_SIZE,
                )
            )
            if options.dry_run:
                await validate_pages(connector, pages, report)
            else:
                result = await ingest(
                    settings, GEM, pages, connector.normalize, checkpoint=checkpoint
                )
                saved = result.checkpoint
                assert saved is not None
                report.status = result.status
                report.error = result.error
                report.run_id = result.job_id
                report.valid_records = result.fetched - result.failed
                report.invalid_records = result.failed
                report.inserted = result.inserted
                report.updated = result.updated
                report.unchanged = result.skipped - saved.duplicates - saved.stale
                report.discovered, report.already_stored, report.unverified = (
                    saved.discovered,
                    saved.already_stored,
                    saved.unverified,
                )
                report.duplicates = saved.duplicates
                report.stale = saved.stale
                report.last_successful_page = saved.last_successful_page
                report.next_page = saved.next_page
                report.retry_not_before = saved.retry_not_before
                report.transport_detail = saved.transport_detail
            await record_pause(engine, report)
    except asyncio.CancelledError:
        report.status, report.error = "failed", "cancelled"
    except ProbeError as exc:
        report.status, report.error = "failed", exc.code
        report.transport_detail = exc.transport
        report.retry_not_before = retry_deadline(exc.retry_after)
        await record_pause(engine, report)
    finally:
        connector.reserve_request = None
        await engine.dispose()
    report.pages_fetched = fetched.pages
    report.records_fetched = fetched.records
    metrics = connector.request_metrics
    report.requests = metrics.requests
    report.request_failures = metrics.failures
    if metrics.requests:
        report.average_request_seconds = round(metrics.seconds / metrics.requests, 4)
    report.execution_seconds = round(perf_counter() - began, 4)
    return report
