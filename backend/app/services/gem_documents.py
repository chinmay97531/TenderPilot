"""Durable, authorization-gated GeM PDF acquisition ahead of extraction and indexing."""

import asyncio
import random
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
from sqlalchemy import and_, case, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import Settings
from app.db.models.document import DocumentAcquisition, DocumentAcquisitionState, DocumentVersion
from app.db.models.tender import Tender, TenderDocument, TenderSource
from app.integrations.tenders.gem import SOURCE_KEY
from app.integrations.tenders.gem_http import ProbeError, retry_deadline
from app.services.document_acquisition import download_verified, persist_version, reference_url
from app.services.document_storage import DocumentError, StoredPDF
from app.services.gem_budget import SERVERLESS_LEASE_SECONDS, GeMProgress, locked_state

REFERENCE_PATTERN = (
    r"^https://bidplus\.gem\.gov\.in/(?:showbidDocument|showradocumentPdf)/[0-9]{1,180}$"
)
STOP = {"access_restricted", "access_disabled", "missing_csrf", "ambiguous_csrf", "session_expired"}
RETRY = {"rate_limited", "unavailable", "request_failed", "network_error"}
BUDGET_STOP = {
    "source_paused",
    "daily_request_budget",
    "batch_document_budget",
    "batch_byte_budget",
    "retry_not_before",
}


def observed_reference(url: str, metadata: Mapping[str, object]) -> bool:
    """Require an actual link in the listing for inferred connector references."""
    return any(
        value == url or (isinstance(value, list) and url in value) for value in metadata.values()
    )


def supported(url: str) -> bool:
    try:
        reference_url(url)
    except (DocumentError, ValueError):
        return False
    return True


def enabled(settings: Settings) -> bool:
    return settings.gem_remote_enabled and settings.storage_backend == "s3"


async def enqueue(
    session: AsyncSession, settings: Settings, document_id: UUID, observed_at: datetime
) -> None:
    if not enabled(settings):
        return
    now = datetime.now(UTC)
    job = DocumentAcquisition
    stored = job.status == "stored"
    statement = insert(job).values(
        document_id=document_id, requested_at=observed_at, available_at=now
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[job.document_id],
            set_={
                "requested_at": observed_at,
                "status": case((stored, "queued"), else_=job.status),
                "attempts": case((stored, 0), else_=job.attempts),
                "available_at": case(
                    (
                        stored,
                        func.greatest(
                            now,
                            job.last_started_at
                            + timedelta(seconds=settings.gem_document_recheck_seconds),
                        ),
                    ),
                    else_=job.available_at,
                ),
                "error_code": case((stored, None), else_=job.error_code),
            },
            where=and_(
                job.requested_at < observed_at, job.status.in_(("stored", "queued", "fetching"))
            ),
        )
    )


@dataclass(frozen=True)
class Claim:
    document_id: UUID
    tender_id: UUID
    url: str
    token: UUID
    attempts: int
    requested_at: datetime


def active_tender(now: datetime) -> ColumnElement[bool]:
    return and_(
        Tender.source_status.not_in(("closed", "cancelled")),
        or_(Tender.closes_at.is_(None), Tender.closes_at > now),
    )


async def source_state(session: AsyncSession) -> DocumentAcquisitionState:
    return await locked_state(session)


async def claim_one(
    session: AsyncSession, settings: Settings, *, scheduled: bool = False
) -> Claim | None:
    if not enabled(settings):
        return None
    source = await session.get(TenderSource, SOURCE_KEY)
    if source is None or not source.enabled:
        return None
    now = datetime.now(UTC)
    state = await source_state(session)
    state.last_worker_at = now
    if scheduled:
        state.last_scheduled_at = now
    if state.pause_code or (state.next_request_at and state.next_request_at > now):
        return None
    expired = and_(DocumentAcquisition.status == "fetching", DocumentAcquisition.lease_until <= now)
    await session.execute(
        update(DocumentAcquisition)
        .where(expired, DocumentAcquisition.attempts >= settings.document_max_attempts)
        .values(status="failed", claim=None, lease_until=None, error_code="lease_expired")
    )
    result = (
        await session.execute(
            select(DocumentAcquisition, TenderDocument, Tender)
            .join(TenderDocument, TenderDocument.id == DocumentAcquisition.document_id)
            .join(Tender, Tender.id == TenderDocument.tender_id)
            .where(
                Tender.source_key == SOURCE_KEY,
                DocumentAcquisition.attempts < settings.document_max_attempts,
                or_(
                    expired,
                    and_(
                        DocumentAcquisition.status == "queued",
                        DocumentAcquisition.available_at <= now,
                    ),
                ),
            )
            .order_by(
                case((active_tender(now), 0), else_=1),
                DocumentAcquisition.requested_at.desc(),
                Tender.closes_at.asc().nulls_last(),
                DocumentAcquisition.available_at,
                DocumentAcquisition.document_id,
            )
            .limit(1)
            .with_for_update(of=DocumentAcquisition, skip_locked=True)
        )
    ).first()
    if result is None:
        return None
    job, document, tender = result._tuple()
    if not supported(document.url) or not (
        document.processing_status == "linked"
        or observed_reference(document.url, tender.raw_metadata)
    ):
        job.status, job.error_code, job.claim, job.lease_until = (
            "failed",
            "unverified_reference",
            None,
            None,
        )
        return None
    token = uuid4()
    job.status, job.claim, job.last_started_at = "fetching", token, now
    job.attempts += 1
    state.download_requests += 1
    job.lease_until = now + timedelta(seconds=settings.document_timeout_seconds + 120)
    if not settings.gem_budget_ready:
        state.next_request_at = now + timedelta(seconds=settings.gem_document_request_delay_seconds)
    return Claim(job.document_id, tender.id, document.url, token, job.attempts, job.requested_at)


async def finish(
    session: AsyncSession,
    settings: Settings,
    claim: Claim,
    stored: StoredPDF | None,
    error: DocumentError | ProbeError | None,
) -> None:
    state = await source_state(session)
    # Keep the same lock ordering as manual imports and source updates.
    await session.get(Tender, claim.tender_id, with_for_update=True)
    job = await session.get(DocumentAcquisition, claim.document_id, with_for_update=True)
    document = await session.get(TenderDocument, claim.document_id)
    if job is None or document is None or job.claim != claim.token:
        return
    now = datetime.now(UTC)
    job.claim, job.lease_until = None, None
    if error is None and stored is not None:
        duplicate = await session.scalar(
            select(DocumentVersion.id).where(
                DocumentVersion.document_id == document.id,
                DocumentVersion.sha256 == stored.checksum,
            )
        )
        await persist_version(session, document, stored, "source-document.pdf", settings)
        if settings.gem_budget_ready:
            progress = GeMProgress.model_validate(state.coordination)
            if duplicate:
                progress.batch.duplicates += 1
            else:
                progress.batch.stored += 1
            state.coordination = progress.model_dump(mode="json")
        else:
            state.next_request_at = now + timedelta(
                seconds=settings.gem_document_request_delay_seconds
            )
        state.stored_payloads += 1
        job.status, job.error_code = "stored", None
        if job.requested_at > claim.requested_at:
            job.status, job.attempts = "queued", 0
            job.available_at = now + timedelta(seconds=settings.gem_document_recheck_seconds)
        return
    assert error is not None
    job.error_code = error.code
    if error.code in BUDGET_STOP:
        job.status = "queued"
        job.attempts -= 1
        return
    if error.code in STOP:
        state.pause_code = error.code
        job.status = "queued"
        job.attempts -= 1
        return
    base = 30 * 2 ** (claim.attempts - 1)
    delay = timedelta(seconds=min(3600, base + random.uniform(0, base / 4)))
    retry_at = retry_deadline(error.retry_after) if isinstance(error, ProbeError) else None
    if error.code == "rate_limited" or retry_at:
        state.next_request_at = max(state.next_request_at or now, retry_at or now + delay)
    if (
        error.code in RETRY or (isinstance(error, DocumentError) and error.retryable)
    ) and job.attempts < settings.document_max_attempts:
        job.status = "queued"
        job.available_at = max(now + delay, retry_at or now)
    else:
        job.status = "failed"


async def _lease_held(session: AsyncSession, owner: str) -> bool:
    state = await locked_state(session)
    progress = GeMProgress.model_validate(state.coordination)
    now = datetime.now(UTC)
    return (
        progress.serverless_lease_owner == owner
        and progress.serverless_lease_until is not None
        and progress.serverless_lease_until > now
    )


async def _claim_batch_lease(session: AsyncSession, owner: str, *, seconds: int) -> bool:
    """Exclusive GeM download lease stored in coordination JSONB (Neon-safe)."""
    state = await locked_state(session)
    progress = GeMProgress.model_validate(state.coordination)
    now = datetime.now(UTC)
    if (
        progress.serverless_lease_owner
        and progress.serverless_lease_until
        and progress.serverless_lease_until > now
        and progress.serverless_lease_owner != owner
    ):
        return False
    progress.serverless_lease_owner = owner
    progress.serverless_lease_until = now + timedelta(seconds=seconds)
    state.coordination = progress.model_dump(mode="json")
    return True


async def _release_batch_lease(session: AsyncSession, owner: str) -> None:
    state = await locked_state(session)
    progress = GeMProgress.model_validate(state.coordination)
    if progress.serverless_lease_owner == owner:
        progress.serverless_lease_owner = None
        progress.serverless_lease_until = None
        state.coordination = progress.model_dump(mode="json")


async def run_batch(
    engine: AsyncEngine,
    settings: Settings,
    *,
    scheduled: bool = False,
    transport: httpx.MockTransport | None = None,
    require_lease_owner: str | None = None,
) -> int:
    if not enabled(settings) or (transport is None and not settings.gem_budget_ready):
        return 0
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    count = 0
    owns_lease = require_lease_owner is None
    owner = require_lease_owner or f"batch:{uuid4()}"
    lease_seconds = max(
        SERVERLESS_LEASE_SECONDS,
        int(
            settings.gem_document_batch_size
            * (settings.document_timeout_seconds + settings.gem_document_request_delay_seconds + 45)
        ),
    )
    try:
        if owns_lease:
            async with sessions.begin() as session:
                if not await _claim_batch_lease(session, owner, seconds=lease_seconds):
                    return 0
        else:
            async with sessions.begin() as session:
                if not await _lease_held(session, owner):
                    return 0
        for _ in range(settings.gem_document_batch_size):
            async with sessions.begin() as session:
                if not await _lease_held(session, owner):
                    break
                job = await claim_one(session, settings, scheduled=scheduled)
            if job is None:
                break
            stored, error = None, None
            try:
                stored = await download_verified(
                    job.url,
                    settings,
                    retry_transport=False,
                    transport=transport,
                    budget_engine=engine if settings.gem_budget_ready else None,
                )
            except (DocumentError, ProbeError) as exc:
                error = exc
            except OSError:
                error = DocumentError("document_io_failure", retryable=True)
            async with sessions.begin() as session:
                await finish(session, settings, job, stored, error)
            count += 1
            if error and (
                error.code in STOP | BUDGET_STOP
                or error.code == "rate_limited"
                or (isinstance(error, ProbeError) and error.retry_after is not None)
            ):
                break
            if count < settings.gem_document_batch_size:
                await asyncio.sleep(settings.gem_document_request_delay_seconds)
    finally:
        if owns_lease:
            async with sessions.begin() as session:
                await _release_batch_lease(session, owner)
    return count


def verified_reference() -> ColumnElement[bool]:
    values = func.jsonb_each(Tender.raw_metadata).table_valued("key", "value")
    observed = exists(
        select(1)
        .select_from(values)
        .where(
            or_(
                values.c.value == func.to_jsonb(TenderDocument.url),
                and_(
                    func.jsonb_typeof(values.c.value) == "array",
                    values.c.value.bool_op("@>")(func.jsonb_build_array(TenderDocument.url)),
                ),
            )
        )
        .correlate(Tender, TenderDocument)
    )
    return and_(
        Tender.source_key == SOURCE_KEY,
        TenderDocument.url.op("~")(REFERENCE_PATTERN),
        or_(TenderDocument.processing_status == "linked", observed),
    )


async def backfill(
    session: AsyncSession,
    settings: Settings,
    *,
    max_tenders: int,
    max_documents: int,
    include_expired: bool,
    dry_run: bool,
) -> dict[str, int]:
    now = datetime.now(UTC)
    missing = and_(
        verified_reference(),
        ~exists(
            select(DocumentAcquisition.document_id).where(
                DocumentAcquisition.document_id == TenderDocument.id
            )
        ),
        ~exists(select(DocumentVersion.id).where(DocumentVersion.document_id == TenderDocument.id)),
    )
    if not include_expired:
        missing = and_(missing, active_tender(now))
    tenders = (
        select(Tender.id)
        .join(TenderDocument)
        .where(missing)
        .group_by(Tender.id)
        .order_by(
            case((active_tender(now), 0), else_=1), Tender.closes_at.asc().nulls_last(), Tender.id
        )
        .limit(max_tenders)
    )
    rows = (
        (
            await session.execute(
                select(TenderDocument.id, Tender.id)
                .join(Tender)
                .where(missing, Tender.id.in_(tenders))
                .order_by(
                    case((active_tender(now), 0), else_=1),
                    Tender.closes_at.asc().nulls_last(),
                    Tender.id,
                    TenderDocument.id,
                )
                .limit(max_documents)
            )
        )
        .tuples()
        .all()
    )
    queued = 0
    if rows and not dry_run:
        inserted = await session.scalars(
            insert(DocumentAcquisition)
            .values(
                [
                    {"document_id": document, "requested_at": now, "available_at": now}
                    for document, _ in rows
                ]
            )
            .on_conflict_do_nothing()
            .returning(DocumentAcquisition.document_id)
        )
        queued = len(inserted.all())
    return {
        "documents": len(rows),
        "tenders": len({tender for _, tender in rows}),
        "queued": queued,
        "maximum_download_bytes": len(rows) * settings.document_max_bytes,
    }


async def retry_failed(session: AsyncSession, limit: int, *, resume_source: bool = False) -> int:
    if resume_source:
        state = await source_state(session)
        state.pause_code = None
    rows = await session.scalars(
        select(DocumentAcquisition)
        .where(DocumentAcquisition.status == "failed")
        .order_by(DocumentAcquisition.available_at, DocumentAcquisition.document_id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    count = 0
    for row in rows:
        row.status, row.attempts, row.error_code = "queued", 0, None
        row.available_at = datetime.now(UTC)
        count += 1
    return count
