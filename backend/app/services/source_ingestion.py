"""Import normalized source pages with durable per-page transactions."""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.tender import (
    IngestionJob,
    Tender,
    TenderCategory,
    TenderDocument,
    TenderRevision,
    TenderSource,
)
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, normalize_gem, parse_listing
from app.integrations.tenders.gem_http import ProbeError
from app.integrations.tenders.source import (
    NormalizedTender,
    ObservedPage,
    SourceInfo,
    TenderSourceConnector,
)

MAX_CAPTURE_BYTES = 4_000_000
Normalize = Callable[[object], NormalizedTender]


@dataclass(frozen=True)
class RunResult:
    job_id: UUID
    status: str
    pages: int
    fetched: int
    inserted: int
    updated: int
    skipped: int
    failed: int
    error: str | None


def content_hash(tender: NormalizedTender) -> str:
    serialized = json.dumps(
        tender.model_dump(mode="json"), sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return sha256(serialized.encode()).hexdigest()


async def set_private_fields(session: AsyncSession, row: Tender, record: NormalizedTender) -> None:
    row.title = record.title or record.reference_number
    row.description = record.description
    row.department = record.department
    row.organization = record.organization
    row.published_on = record.published_on
    row.closes_at = record.closes_at
    row.estimated_value = record.estimated_value
    row.emd = record.emd
    row.source_status = record.status
    row.category_id = None
    if record.category:
        await session.execute(
            insert(TenderCategory).values(name=record.category).on_conflict_do_nothing()
        )
        row.category_id = await session.scalar(
            select(TenderCategory.id).where(TenderCategory.name == record.category)
        )


async def upsert_record(
    session: AsyncSession,
    info: SourceInfo,
    record: NormalizedTender,
    observed: datetime,
    synced: datetime,
) -> str:
    fingerprint = content_hash(record)
    # The caller holds the source lock. Probe captures can link to an existing NICSI UUID by
    # the exact legacy identity without changing its publicly released fields.
    row = await session.scalar(
        select(Tender)
        .where(
            Tender.source_key == info.code,
            or_(
                Tender.provider_external_id == record.external_id,
                Tender.external_id == record.external_id,
            ),
        )
        .order_by(Tender.provider_external_id.is_not(None).desc())
        .limit(1)
    )
    if row is None and info == GEM:
        row = await session.scalar(
            select(Tender).where(
                Tender.source_key == info.code,
                Tender.external_id == record.reference_number,
            )
        )
    inserted = row is None
    if row is not None:
        if row.reference_number != record.reference_number or (
            row.provider_external_id not in (None, record.external_id)
        ):
            raise ProbeError("Conflicting source identity.", code="identity_conflict")
        if row.connector_observed_at is not None and row.connector_observed_at >= observed:
            row.connector_seen_at = synced
            return "skipped"
        if row.connector_fingerprint == fingerprint:
            row.connector_observed_at = observed
            row.connector_seen_at = synced
            if not row.catalog_visible:
                row.last_synced_at = synced
            return "skipped"
        if row.connector_fingerprint:
            session.add(
                TenderRevision(
                    tender_id=row.id,
                    fingerprint=fingerprint,
                    previous_fingerprint=row.connector_fingerprint,
                )
            )
    else:
        row = Tender(
            source_key=info.code,
            external_id=record.external_id,
            reference_number=record.reference_number,
            catalog_visible=False,
            official_url="https://gem.gov.in/" if info == GEM else info.homepage,
            listing_url=info.homepage,
            fingerprint=fingerprint,
            source_observed_at=observed,
            last_synced_at=synced,
        )
        session.add(row)

    row.provider_external_id = record.external_id
    row.ministry = record.ministry
    row.quantity = record.quantity
    row.tender_type = record.tender_type
    row.starts_at = record.starts_at
    row.parent_reference = record.parent_reference
    row.has_corrigendum = record.corrigendum
    row.has_representation = record.representation
    row.raw_metadata = record.raw_metadata
    row.connector_observed_at = observed
    row.connector_seen_at = synced
    row.connector_fingerprint = fingerprint
    if not row.catalog_visible:
        # Category lookup may flush pending inserts, so supply required fields first.
        with session.no_autoflush:
            await set_private_fields(session, row, record)
        row.fingerprint = fingerprint
        row.source_observed_at = observed
        row.last_synced_at = row.updated_at = synced
    if record.document_url:
        await session.flush()
        await session.execute(
            insert(TenderDocument)
            .values(
                tender_id=row.id,
                title="Bid document",
                url=record.document_url,
                processing_status="unverified",
            )
            .on_conflict_do_nothing(index_elements=["tender_id", "url"])
        )
    return "inserted" if inserted else "updated"


async def apply_page(
    session: AsyncSession,
    job: IngestionJob,
    info: SourceInfo,
    observed_page: ObservedPage,
    normalize: Normalize,
) -> None:
    source = await session.get(TenderSource, info.code, with_for_update=True)
    if source is None or not source.enabled:
        raise ProbeError("Ingestion is disabled for this source.", code="source_disabled")
    synced = datetime.now(UTC)
    if observed_page.observed_at.utcoffset() is None:
        raise ProbeError("Page observation requires a timezone.", code="invalid_observation")
    for obj in observed_page.page.records:
        try:
            record = normalize(obj)
            if record.source != info.code:
                raise ProbeError(
                    "Normalized source does not match connector.", code="invalid_source"
                )
            outcome = await upsert_record(session, info, record, observed_page.observed_at, synced)
        except (ProbeError, ValidationError, ValueError, OverflowError):
            job.records_failed += 1
            continue
        if outcome == "inserted":
            job.records_inserted += 1
        elif outcome == "updated":
            job.records_updated += 1
        else:
            job.records_skipped += 1
    job.pages_processed += 1
    job.records_seen += len(observed_page.page.records)
    job.records_changed = job.records_inserted + job.records_updated


async def ingest(
    settings: Settings,
    info: SourceInfo,
    pages: AsyncGenerator[ObservedPage, None],
    normalize: Normalize,
) -> RunResult:
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as session:
            await session.execute(
                insert(TenderSource)
                .values(
                    key=info.code,
                    name=info.name,
                    homepage=info.homepage,
                )
                .on_conflict_do_nothing()
            )
            job = IngestionJob(source_key=info.code, status="running")
            session.add(job)
        job_id = job.id
        error = None
        try:
            async with aclosing(pages):
                async with sessions() as session:
                    source = await session.get(TenderSource, info.code)
                    if source is None or not source.enabled:
                        raise ProbeError(
                            "Ingestion is disabled for this source.", code="source_disabled"
                        )
                async for page in pages:
                    async with sessions.begin() as session:
                        current = await session.get(IngestionJob, job_id)
                        assert current is not None
                        await apply_page(session, current, info, page, normalize)
        except asyncio.CancelledError:
            await finish(sessions, job_id, "cancelled")
            raise
        except Exception as exc:
            error = exc.code if isinstance(exc, ProbeError) else type(exc).__name__
        return await finish(sessions, job_id, error)
    finally:
        await engine.dispose()


async def finish(
    sessions: async_sessionmaker[AsyncSession],
    job_id: UUID,
    error: str | None,
) -> RunResult:
    async with sessions.begin() as session:
        job = await session.get(IngestionJob, job_id)
        assert job is not None
        job.status = "failed" if error else "succeeded"
        job.finished_at = datetime.now(UTC)
        job.error_code = error or ("invalid_records" if job.records_failed else None)
        return RunResult(
            job_id,
            job.status,
            job.pages_processed,
            job.records_seen,
            job.records_inserted,
            job.records_updated,
            job.records_skipped,
            job.records_failed,
            job.error_code,
        )


def load_capture(path: Path) -> ObservedPage:
    with path.open("rb") as file:
        data = file.read(MAX_CAPTURE_BYTES + 1)
        observed = datetime.fromtimestamp(os.fstat(file.fileno()).st_mtime, UTC)
    if len(data) > MAX_CAPTURE_BYTES:
        raise ProbeError("GeM capture exceeds the size limit.", code="invalid_capture")
    try:
        page = parse_listing(json.loads(data))
    except (ValueError, UnicodeError, RecursionError):
        raise ProbeError("GeM capture is not valid JSON.", code="invalid_capture") from None
    return ObservedPage(page, observed)


async def local_pages(path: Path) -> AsyncGenerator[ObservedPage, None]:
    yield await asyncio.to_thread(load_capture, path)


async def ingest_gem_json(settings: Settings, path: Path) -> RunResult:
    return await ingest(settings, GEM, local_pages(path), normalize_gem)


async def connector_pages(
    connector: TenderSourceConnector, max_pages: int
) -> AsyncGenerator[ObservedPage, None]:
    if max_pages < 1:
        raise ProbeError("The page limit must be positive.", code="invalid_page_limit")
    async with connector:
        page_number = 1
        observed = datetime.now(UTC)
        for _ in range(max_pages):
            page = await connector.fetch_page(page_number)
            yield ObservedPage(page, observed)
            if page.next_page is None:
                break
            if page.next_page <= page_number:
                raise ProbeError("Pagination did not advance.", code="invalid_page")
            page_number = page.next_page


async def ingest_connector(
    settings: Settings,
    connector: TenderSourceConnector,
    *,
    max_pages: int,
) -> RunResult:
    return await ingest(
        settings, connector.info, connector_pages(connector, max_pages), connector.normalize
    )
