from datetime import UTC, datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import distinct, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.ai.gemini_quota import quota_key_prefix
from app.core.config import Settings
from app.db.models.document import DocumentAcquisition, DocumentAcquisitionState, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import IngestionJob, Tender, TenderDocument
from app.integrations.tenders.gem import SOURCE_KEY
from app.retrieval.jobs import EXTRACTED
from app.retrieval.provider import layout, profile
from app.schemas.documents import AcquisitionBatchMetrics, AcquisitionMetrics
from app.services.gem_budget import Batch, GeMProgress, window_number
from app.services.gem_documents import active_tender, auction_candidate, enabled, verified_reference


async def read_acquisition_metrics(
    session: AsyncSession, settings: Settings, cache: Redis | None = None
) -> AcquisitionMetrics:
    queue = dict(
        (
            await session.execute(
                select(DocumentAcquisition.status, func.count()).group_by(
                    DocumentAcquisition.status
                )
            )
        )
        .tuples()
        .all()
    )
    errors = (
        (
            await session.execute(
                select(DocumentAcquisition.error_code, func.count())
                .where(DocumentAcquisition.error_code.is_not(None))
                .group_by(DocumentAcquisition.error_code)
                .order_by(func.count().desc())
                .limit(10)
            )
        )
        .tuples()
        .all()
    )
    s3_keys = (
        select(DocumentVersion.storage_key, func.max(DocumentVersion.size_bytes).label("bytes"))
        .where(DocumentVersion.storage_key.startswith("s3/"))
        .group_by(DocumentVersion.storage_key)
        .subquery()
    )
    storage = (
        await session.execute(select(func.count(), func.coalesce(func.sum(s3_keys.c.bytes), 0)))
    ).one()
    current = (IndexJob.profile == profile(settings), IndexJob.layout == layout(settings))
    newer = aliased(DocumentVersion)
    latest = ~exists(
        select(newer.id).where(
            newer.document_id == DocumentVersion.document_id,
            newer.version_number > DocumentVersion.version_number,
        )
    )
    state = await session.get(DocumentAcquisitionState, SOURCE_KEY)
    last_sync: datetime | None = await session.scalar(
        select(func.max(IngestionJob.finished_at)).where(
            IngestionJob.source_key == SOURCE_KEY,
            IngestionJob.status == "succeeded",
            IngestionJob.records_failed == 0,
        )
    )
    quota_paused = None
    if (
        cache is not None
        and settings.rag_enabled
        and settings.rag_provider == "gemini"
        and settings.gemini_api_key
    ):
        try:
            quota_paused = bool(
                await cache.exists(quota_key_prefix(settings.gemini_api_key) + ":quota")
            )
        except RedisError:
            pass
    progress = GeMProgress.model_validate(state.coordination if state else {})
    now = datetime.now(UTC)
    lease_active = bool(
        progress.serverless_lease_owner
        and progress.serverless_lease_until
        and progress.serverless_lease_until > now
    )
    references = (
        select(func.count()).select_from(TenderDocument).join(Tender).where(verified_reference())
    )
    eligible = (
        select(func.count())
        .select_from(TenderDocument)
        .join(Tender)
        .where(or_(verified_reference(), auction_candidate(settings, now)))
    )
    stored = exists(
        select(DocumentVersion.id).where(DocumentVersion.document_id == TenderDocument.id)
    )
    searchable = (
        select(TenderDocument.id, Tender.id.label("tender_id"))
        .select_from(Tender)
        .join(TenderDocument, TenderDocument.tender_id == Tender.id)
        .join(DocumentVersion, DocumentVersion.document_id == TenderDocument.id)
        .join(IndexJob, IndexJob.version_id == DocumentVersion.id)
        .where(
            *current,
            Tender.catalog_visible.is_(True),
            TenderDocument.assistant_searchable.is_(True),
            TenderDocument.processing_status != "unverified",
            DocumentVersion.status.in_(EXTRACTED),
            IndexJob.status == "ready",
            IndexJob.chunks_built.is_(True),
            latest,
        )
        .subquery()
    )

    def batch_summary(batch: Batch | None) -> AcquisitionBatchMetrics | None:
        if batch is None or batch.window < 0:
            return None
        return AcquisitionBatchMetrics(
            documents=len(batch.documents),
            reserved_bytes=batch.reserved_bytes,
            requests=batch.requests,
            stored=batch.stored,
            duplicates=batch.duplicates,
        )

    scheduled = progress.last_coordinated
    next_run = (
        scheduled + timedelta(seconds=settings.gem_sync_interval_seconds)
        if scheduled
        and settings.gem_sync_interval_seconds
        and enabled(settings)
        and settings.gem_budget_ready
        else None
    )
    current_window = progress.batch.window == window_number(now)
    # Keep ingestion health scoped to GeM. Imported PDFs are not network downloads.
    outcomes = (
        await session.execute(
            select(
                func.max(DocumentAcquisition.last_started_at).label("attempt"),
                func.max(DocumentVersion.created_at)
                .filter(DocumentAcquisition.status == "stored")
                .label("stored"),
                func.max(DocumentVersion.finished_at)
                .filter(DocumentVersion.status.in_(EXTRACTED))
                .label("extracted"),
                func.count().filter(DocumentVersion.status == "ocr_required").label("ocr"),
            )
            .select_from(TenderDocument)
            .join(Tender)
            .outerjoin(DocumentAcquisition)
            .outerjoin(DocumentVersion)
            .where(Tender.source_key == SOURCE_KEY)
        )
    ).one()
    unverified = await session.scalar(
        select(func.count())
        .select_from(TenderDocument)
        .join(Tender)
        .where(
            Tender.source_key == SOURCE_KEY,
            active_tender(now),
            TenderDocument.processing_status == "unverified",
            ~verified_reference(),
        )
    )
    return AcquisitionMetrics(
        last_download_attempt=progress.last_download_attempt or outcomes.attempt,
        last_download=progress.last_download or outcomes.stored,
        last_extraction=outcomes.extracted,
        last_indexed=progress.last_indexed,
        unverified_links=unverified or 0,
        ocr_required=outcomes.ocr,
        verified_references=await session.scalar(references) or 0,
        eligible_remaining=await session.scalar(eligible.where(active_tender(now), ~stored)) or 0,
        total_http_requests=progress.total_requests,
        daily_http_requests=progress.daily_requests
        if progress.day == now.date().isoformat()
        else 0,
        daily_request_limit=settings.gem_approved_requests_per_day,
        document_limit=settings.gem_document_limit,
        batch_byte_limit=settings.gem_max_batch_bytes,
        next_scheduled=next_run,
        last_coordinated=scheduled,
        batch=batch_summary(progress.batch) if current_window else None,
        previous_batch=batch_summary(progress.previous_batch if current_window else progress.batch),
        searchable_documents=await session.scalar(select(func.count(distinct(searchable.c.id))))
        or 0,
        enabled=enabled(settings) and settings.gem_budget_ready,
        tenders=await session.scalar(select(func.count()).select_from(Tender)) or 0,
        discovered=await session.scalar(select(func.count()).select_from(TenderDocument)) or 0,
        pending_downloads=queue.get("queued", 0) + queue.get("fetching", 0),
        downloaded=await session.scalar(
            select(func.count())
            .select_from(DocumentAcquisition)
            .where(
                exists(
                    select(DocumentVersion.id).where(
                        DocumentVersion.document_id == DocumentAcquisition.document_id
                    )
                )
            )
        )
        or 0,
        download_requests=state.download_requests if state else 0,
        stored_payloads=state.stored_payloads if state else 0,
        failed_downloads=queue.get("failed", 0),
        stored_pdfs=storage[0],
        stored_bytes=storage[1],
        extracted=await session.scalar(
            select(func.count())
            .select_from(DocumentVersion)
            .where(DocumentVersion.status.in_(EXTRACTED))
        )
        or 0,
        pending_embeddings=await session.scalar(
            select(func.count())
            .select_from(IndexJob)
            .where(*current, IndexJob.status.in_(("queued", "chunking", "embedding")))
        )
        or 0,
        indexed=await session.scalar(
            select(func.count()).select_from(IndexJob).where(*current, IndexJob.status == "ready")
        )
        or 0,
        searchable_tenders=await session.scalar(
            select(func.count(distinct(searchable.c.tender_id)))
        )
        or 0,
        last_sync=last_sync,
        last_worker=state.last_worker_at if state else None,
        last_scheduled=state.last_scheduled_at if state else None,
        next_request=state.next_request_at if state else None,
        pause_reason=state.pause_code if state else None,
        quota_paused=quota_paused,
        recent_errors={code: count for code, count in errors if code},
        execution_mode=settings.ingestion_execution_mode,
        serverless_document_limit=settings.serverless_ingestion_document_limit,
        serverless_time_budget_seconds=settings.serverless_ingestion_time_budget_seconds,
        lease_active=lease_active,
        last_serverless_run=progress.last_serverless_run,
    )
