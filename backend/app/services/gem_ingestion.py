"""One bounded GeM listing run using the existing page ingestion service."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import DateTime, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import Settings
from app.db.models.tender import IngestionJob, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, PAGE_SIZE, GemConnector
from app.integrations.tenders.gem_http import LISTING_QUERY, ProbeError, retry_deadline
from app.integrations.tenders.source import ObservedPage
from app.services.source_ingestion import ConnectorCheckpoint, connector_pages, ingest

LOCK = "hashtext('tenderpilot:gem-bounded-ingestion')"


class GemRunOptions(BaseModel):
    max_pages: int = Field(default=2, ge=1, le=10)
    start_page: int = Field(default=1, ge=1, le=2_147_483_647)
    max_records: int = Field(default=100, ge=PAGE_SIZE, le=100)
    request_delay: float = Field(default=2, ge=0, allow_inf_nan=False)
    dry_run: bool = False
    resume: UUID | None = None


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
    dry_run: bool = False
    run_id: UUID | None = None
    pages_fetched: int = 0
    records_fetched: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicates: int = 0
    stale: int = 0
    request_failures: int = 0
    requests: int = 0
    execution_seconds: float = 0
    average_request_seconds: float | None = None
    last_successful_page: int | None = None
    next_page: int | None = None
    retry_not_before: datetime | None = None


async def prepare_checkpoint(
    connection: AsyncConnection, options: GemRunOptions, query: str = LISTING_QUERY
) -> ConnectorCheckpoint:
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
    if options.resume is None:
        return ConnectorCheckpoint(
            query=query,
            observed_at=now,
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


async def run_gem(
    settings: Settings,
    connector: GemConnector,
    options: GemRunOptions,
) -> GemReport:
    began = perf_counter()
    engine = create_database_engine(settings)
    fetched = Fetched()
    report = GemReport(dry_run=options.dry_run)
    try:
        async with engine.connect() as connection:
            if not await connection.scalar(text(f"SELECT pg_try_advisory_lock({LOCK})")):
                raise ProbeError("Another bounded GeM run is active.", code="run_in_progress")
            try:
                checkpoint = await prepare_checkpoint(
                    connection, options, connector.filters.checkpoint_key()
                )
                await connection.commit()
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
                    report.duplicates = saved.duplicates
                    report.stale = saved.stale
                    report.last_successful_page = saved.last_successful_page
                    report.next_page = saved.next_page
                    report.retry_not_before = saved.retry_not_before
            finally:
                await connection.execute(text(f"SELECT pg_advisory_unlock({LOCK})"))
    except asyncio.CancelledError:
        report.status, report.error = "failed", "cancelled"
    except ProbeError as exc:
        report.status, report.error = "failed", exc.code
        report.retry_not_before = retry_deadline(exc.retry_after)
    finally:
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
