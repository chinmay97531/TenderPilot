"""Track and apply public GeM snapshots without duplicating tender identities."""

import asyncio
import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.tender import IngestionJob, Tender, TenderDocument, TenderRevision, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem import (
    DEPARTMENT,
    ISSUER,
    LISTING_URL,
    MAX_SNAPSHOT_BYTES,
    SOURCE_HOME,
    SOURCE_KEY,
    SOURCE_NAME,
    GemNotice,
    SnapshotFormatError,
    parse_snapshot,
)
from app.services.gem_documents import enqueue, supported
from app.services.source_ingestion import check_source_alert


@dataclass(frozen=True)
class IngestionResult:
    job_id: UUID
    seen: int
    changed: int


def read_snapshot(path: Path) -> tuple[list[GemNotice], datetime]:
    with path.open("rb") as file:
        raw = file.read(MAX_SNAPSHOT_BYTES + 1)
        observed_at = datetime.fromtimestamp(os.fstat(file.fileno()).st_mtime, UTC)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise SnapshotFormatError("GeM snapshot exceeds size limit")
    try:
        return parse_snapshot(raw.decode("utf-8-sig")), observed_at
    except UnicodeDecodeError as exc:
        raise SnapshotFormatError("GeM snapshot must use UTF-8") from exc


async def apply_notices(
    session: AsyncSession,
    notices: list[GemNotice],
    observed_at: datetime,
    synced_at: datetime,
    settings: Settings,
) -> tuple[int, int]:
    if not notices:
        return 0, 0

    # Serialize writes for this source while independent sources use their own lock.
    source = await session.get(TenderSource, SOURCE_KEY, with_for_update=True)
    if source is None or not source.enabled:
        raise SnapshotFormatError("Ingestion is disabled for this source")
    references = [notice.reference_number for notice in notices]
    existing = await session.scalars(
        select(Tender)
        .where(
            Tender.source_key == SOURCE_KEY,
            or_(Tender.external_id.in_(references), Tender.reference_number.in_(references)),
        )
        .order_by(Tender.catalog_visible.desc(), Tender.id)
    )
    tenders: dict[str, Tender] = {}
    for existing_tender in existing:
        tenders.setdefault(existing_tender.reference_number, existing_tender)
    inserted = updated = 0
    for notice in notices:
        external_id = notice.reference_number
        fingerprint = sha256(
            json.dumps(asdict(notice), default=str, sort_keys=True).encode()
        ).hexdigest()
        tender = tenders.get(external_id)
        if (
            tender is not None
            and tender.catalog_visible
            and tender.source_observed_at > observed_at
        ):
            continue
        if tender is not None and tender.catalog_visible and tender.fingerprint == fingerprint:
            tender.source_observed_at = observed_at
            tender.last_synced_at = synced_at
            continue
        if tender is None:
            tender = Tender(
                source_key=SOURCE_KEY,
                external_id=external_id,
                reference_number=external_id,
                organization=ISSUER,
                department=DEPARTMENT,
                listing_url=LISTING_URL,
            )
            session.add(tender)
            inserted += 1
        else:
            updated += 1
            session.add(
                TenderRevision(
                    tender_id=tender.id,
                    previous_fingerprint=tender.fingerprint,
                    fingerprint=fingerprint,
                )
            )

        if tender.catalog_visible is False:
            # Only the issuer snapshot supplies the fields released in the public catalog.
            tender.catalog_visible = True
            tender.external_id = notice.reference_number
            tender.organization = ISSUER
            tender.department = DEPARTMENT
            tender.listing_url = LISTING_URL
            tender.description = None
            tender.category_id = None
            tender.estimated_value = None
            tender.emd = None
            tender.source_status = "unknown"
        tender.title = notice.title
        tender.published_on = notice.published_on
        tender.closes_at = notice.closes_at
        tender.official_url = notice.official_url
        tender.fingerprint = fingerprint
        tender.source_observed_at = observed_at
        tender.last_synced_at = tender.updated_at = synced_at
        if notice.document_url:
            await session.flush()
            await session.execute(
                insert(TenderDocument)
                .values(
                    tender_id=tender.id, title="Published bid document", url=notice.document_url
                )
                .on_conflict_do_nothing(index_elements=["tender_id", "url"])
            )
            if supported(notice.document_url):
                document = await session.scalar(
                    select(TenderDocument).where(
                        TenderDocument.tender_id == tender.id,
                        TenderDocument.url == notice.document_url,
                        TenderDocument.processing_status == "linked",
                    )
                )
                if document:
                    await enqueue(session, settings, document.id, observed_at)
    return inserted, updated


async def ingest_gem_snapshot(settings: Settings, path: Path) -> IngestionResult:
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as session:
            await session.execute(
                insert(TenderSource)
                .values(key=SOURCE_KEY, name=SOURCE_NAME, homepage=SOURCE_HOME)
                .on_conflict_do_nothing()
            )
            job = IngestionJob(source_key=SOURCE_KEY, status="running")
            session.add(job)
        job_id = job.id
        try:
            notices, observed_at = await asyncio.to_thread(read_snapshot, path)
            async with sessions.begin() as session:
                session.add(job)
                job.records_inserted, job.records_updated = await apply_notices(
                    session, notices, observed_at, datetime.now(UTC), settings
                )
                job.records_changed = job.records_inserted + job.records_updated
                job.pages_processed = 1
                job.records_seen = len(notices)
                job.records_skipped = job.records_seen - job.records_changed
                job.status = "succeeded"
                job.finished_at = datetime.now(UTC)
        except Exception as exc:
            async with sessions.begin() as session:
                failed_job = await session.get(IngestionJob, job_id)
                if failed_job is not None:
                    failed_job.status = "failed"
                    failed_job.finished_at = datetime.now(UTC)
                    failed_job.error_code = type(exc).__name__
                    await check_source_alert(session, failed_job)
            raise
        return IngestionResult(job_id, job.records_seen, job.records_changed)
    finally:
        await engine.dispose()
