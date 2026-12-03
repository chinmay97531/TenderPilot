"""Track and apply public GeM snapshots without duplicating tender identities."""

import asyncio
import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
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
    session: AsyncSession, notices: list[GemNotice], observed_at: datetime, synced_at: datetime
) -> int:
    if not notices:
        return 0

    # Serialize writes for this source while independent sources use their own lock.
    await session.execute(
        select(TenderSource.key).where(TenderSource.key == SOURCE_KEY).with_for_update()
    )
    existing = await session.scalars(
        select(Tender).where(
            Tender.source_key == SOURCE_KEY,
            Tender.external_id.in_([notice.reference_number for notice in notices]),
        )
    )
    tenders = {tender.external_id: tender for tender in existing}
    changed = 0
    for notice in notices:
        external_id = notice.reference_number
        fingerprint = sha256(
            json.dumps(asdict(notice), default=str, sort_keys=True).encode()
        ).hexdigest()
        tender = tenders.get(external_id)
        if tender is not None and tender.source_observed_at > observed_at:
            continue
        if tender is not None and tender.fingerprint == fingerprint:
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
        else:
            session.add(
                TenderRevision(
                    tender_id=tender.id,
                    previous_fingerprint=tender.fingerprint,
                    fingerprint=fingerprint,
                )
            )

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
        changed += 1
    return changed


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
                job.records_changed = await apply_notices(
                    session, notices, observed_at, datetime.now(UTC)
                )
                job.records_seen = len(notices)
                job.status = "succeeded"
                job.finished_at = datetime.now(UTC)
        except Exception as exc:
            async with sessions.begin() as session:
                failed_job = await session.get(IngestionJob, job_id)
                if failed_job is not None:
                    failed_job.status = "failed"
                    failed_job.finished_at = datetime.now(UTC)
                    failed_job.error_code = type(exc).__name__
            raise
        return IngestionResult(job_id, job.records_seen, job.records_changed)
    finally:
        await engine.dispose()
