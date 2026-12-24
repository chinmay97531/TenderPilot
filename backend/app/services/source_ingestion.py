"""Import normalized source pages with durable per-page transactions."""

import asyncio
import json
import logging
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from sqlalchemy import exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.document import DocumentAcquisition, DocumentVersion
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
from app.integrations.tenders.gem_http import ProbeError, retry_deadline
from app.integrations.tenders.source import (
    NormalizedTender,
    ObservedPage,
    SourceInfo,
    TenderSourceConnector,
)
from app.repositories.tenders import FAILURE_THRESHOLD, repeated_failures
from app.services.gem_documents import auction_candidate, enqueue, references, supported

MAX_CAPTURE_BYTES = 4_000_000
Normalize = Callable[[object], NormalizedTender]


class ConnectorCheckpoint(BaseModel):
    query: str
    stream: str | None = None
    observed_at: AwareDatetime
    next_page: int | None = Field(ge=1)
    last_successful_page: int | None = Field(default=None, ge=1)
    retry_not_before: AwareDatetime | None = None
    transport_detail: str | None = None
    resumed_from: UUID | None = None
    duplicates: int = Field(default=0, ge=0)
    stale: int = Field(default=0, ge=0)
    discovered: int = 0
    already_stored: int = 0
    unverified: int = 0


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
    checkpoint: ConnectorCheckpoint | None = None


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
    row.category_id = await resolve_category(session, record.category)


async def resolve_category(session: AsyncSession, category: str | None) -> UUID | None:
    if category is None:
        return None
    await session.execute(insert(TenderCategory).values(name=category).on_conflict_do_nothing())
    result = await session.scalars(select(TenderCategory.id).where(TenderCategory.name == category))
    return result.one()


async def reconcile_documents(
    session: AsyncSession,
    settings: Settings,
    row: Tender,
    info: SourceInfo,
    record: NormalizedTender,
    observed: datetime,
    checkpoint: ConnectorCheckpoint | None,
    *,
    changed: bool,
) -> None:
    links = references(record.raw_metadata) if info == GEM else set()
    urls = links | ({record.document_url} if record.document_url else set())
    if not urls:
        return
    await session.flush()
    await session.execute(
        insert(TenderDocument)
        .values(
            [
                dict(
                    tender_id=row.id,
                    title="Bid document" if url == record.document_url else "Source attachment",
                    url=url,
                    document_type="bid" if url == record.document_url else "attachment",
                    processing_status="unverified",
                )
                for url in sorted(urls)
            ]
        )
        .on_conflict_do_nothing(index_elements=["tender_id", "url"])
    )
    if info != GEM:
        return
    documents = await session.execute(
        select(
            TenderDocument,
            exists().where(DocumentVersion.document_id == TenderDocument.id),
            exists().where(DocumentAcquisition.document_id == TenderDocument.id),
            auction_candidate(settings, datetime.now(UTC)),
        )
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .where(TenderDocument.tender_id == row.id, TenderDocument.url.in_(urls))
    )
    for doc, stored, scheduled, candidate in documents:
        if not supported(doc.url) or (doc.processing_status != "linked" and doc.url not in links):
            if checkpoint:
                checkpoint.unverified += 1
            if candidate and not stored and not scheduled:
                await enqueue(session, settings, doc.id, observed)
            continue
        if checkpoint:
            checkpoint.discovered += 1
            checkpoint.already_stored += int(stored)
        if changed or not (stored or scheduled):
            await enqueue(session, settings, doc.id, observed)


async def upsert_record(
    session: AsyncSession,
    info: SourceInfo,
    record: NormalizedTender,
    observed: datetime,
    synced: datetime,
    settings: Settings,
    checkpoint: ConnectorCheckpoint | None = None,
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
            if row.connector_observed_at == observed and row.connector_fingerprint == fingerprint:
                await reconcile_documents(
                    session, settings, row, info, record, observed, checkpoint, changed=False
                )
            return "duplicate" if row.connector_observed_at == observed else "stale"
        if row.connector_fingerprint == fingerprint:
            row.connector_observed_at = observed
            row.connector_seen_at = synced
            if not row.catalog_visible:
                row.last_synced_at = synced
            await reconcile_documents(
                session, settings, row, info, record, observed, checkpoint, changed=False
            )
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
    row.parent_provider_id = record.parent_provider_id
    row.is_boq = record.is_boq
    row.is_custom = record.is_custom
    row.is_global = record.is_global
    row.is_high_value = record.is_high_value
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
    await reconcile_documents(
        session, settings, row, info, record, observed, checkpoint, changed=True
    )
    return "inserted" if inserted else "updated"


async def apply_page(
    session: AsyncSession,
    job: IngestionJob,
    info: SourceInfo,
    observed_page: ObservedPage,
    normalize: Normalize,
    settings: Settings,
) -> None:
    source = await session.get(TenderSource, info.code, with_for_update=True)
    if source is None or not source.enabled:
        raise ProbeError("Ingestion is disabled for this source.", code="source_disabled")
    synced = datetime.now(UTC)
    if observed_page.observed_at.utcoffset() is None:
        raise ProbeError("Page observation requires a timezone.", code="invalid_observation")
    checkpoint = (
        ConnectorCheckpoint.model_validate(job.connector_checkpoint)
        if job.connector_checkpoint is not None
        else None
    )
    if checkpoint is not None and (
        checkpoint.next_page is None or checkpoint.next_page != observed_page.page_number
    ):
        raise ProbeError("Page does not match the saved checkpoint.", code="invalid_checkpoint")
    for obj in observed_page.page.records:
        try:
            record = normalize(obj)
            if record.source != info.code:
                raise ProbeError(
                    "Normalized source does not match connector.", code="invalid_source"
                )
            outcome = await upsert_record(
                session, info, record, observed_page.observed_at, synced, settings, checkpoint
            )
        except (ProbeError, ValidationError, ValueError, OverflowError):
            job.records_failed += 1
            continue
        if outcome == "inserted":
            job.records_inserted += 1
        elif outcome == "updated":
            job.records_updated += 1
        else:
            job.records_skipped += 1
            if checkpoint is not None:
                checkpoint.duplicates += int(outcome == "duplicate")
                checkpoint.stale += int(outcome == "stale")
    if checkpoint is not None:
        checkpoint.last_successful_page = observed_page.page_number
        checkpoint.next_page = observed_page.page.next_page
        job.connector_checkpoint = checkpoint.model_dump(mode="json")
    job.pages_processed += 1
    job.records_seen += len(observed_page.page.records)
    job.records_changed = job.records_inserted + job.records_updated


async def ingest(
    settings: Settings,
    info: SourceInfo,
    pages: AsyncGenerator[ObservedPage, None],
    normalize: Normalize,
    *,
    checkpoint: ConnectorCheckpoint | None = None,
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
            job = IngestionJob(
                source_key=info.code,
                status="running",
                connector_checkpoint=checkpoint.model_dump(mode="json") if checkpoint else None,
            )
            session.add(job)
        job_id = job.id
        error = None
        retry_at = None
        detail = None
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
                        await apply_page(session, current, info, page, normalize, settings)
        except asyncio.CancelledError:
            result = await finish(sessions, job_id, "cancelled")
            if checkpoint is not None:
                return result
            raise
        except ProbeError as exc:
            error = exc.code
            detail = exc.transport
            retry_at = retry_deadline(exc.retry_after)
        except Exception as exc:
            error = type(exc).__name__
        return await finish(sessions, job_id, error, retry_at, detail)
    finally:
        await engine.dispose()


async def check_source_alert(session: AsyncSession, job: IngestionJob) -> None:
    if job.status == "failed" or job.records_failed:
        await session.flush()
        if await session.scalar(select(repeated_failures(job.source_key))):
            logging.getLogger(__name__).warning(
                "ingestion.repeated_failures source=%s threshold=%d",
                job.source_key,
                FAILURE_THRESHOLD,
            )


async def finish(
    sessions: async_sessionmaker[AsyncSession],
    job_id: UUID,
    error: str | None,
    retry_at: datetime | None = None,
    detail: str | None = None,
) -> RunResult:
    async with sessions.begin() as session:
        job = await session.get(IngestionJob, job_id)
        assert job is not None
        job.status = "failed" if error else "succeeded"
        job.finished_at = datetime.now(UTC)
        job.error_code = error or ("invalid_records" if job.records_failed else None)
        checkpoint = (
            ConnectorCheckpoint.model_validate(job.connector_checkpoint)
            if job.connector_checkpoint is not None
            else None
        )
        if checkpoint is not None and (retry_at is not None or detail is not None):
            checkpoint.transport_detail = detail
            checkpoint.retry_not_before = retry_at
            job.connector_checkpoint = checkpoint.model_dump(mode="json")
        await check_source_alert(session, job)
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
            checkpoint,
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
    connector: TenderSourceConnector,
    max_pages: int,
    *,
    start_page: int = 1,
    observed_at: datetime | None = None,
    max_records: int | None = None,
    page_size: int | None = None,
) -> AsyncGenerator[ObservedPage, None]:
    if max_pages < 1 or start_page < 1:
        raise ProbeError("Page limits must be positive.", code="invalid_page_limit")
    if max_records is not None and (page_size is None or not 1 <= page_size <= max_records):
        raise ProbeError("The record limit must allow one full page.", code="invalid_record_limit")
    async with connector:
        page_number = start_page
        observed = observed_at or datetime.now(UTC)
        remaining = max_records
        for _ in range(max_pages):
            if remaining is not None and page_size is not None and remaining < page_size:
                break
            page = await connector.fetch_page(page_number)
            if page.next_page is not None and page.next_page <= page_number:
                raise ProbeError("Pagination did not advance.", code="invalid_page")
            yield ObservedPage(page, observed, page_number)
            if page.next_page is None:
                break
            if remaining is not None:
                remaining -= len(page.records)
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
