"""Bounded repair of existing GeM jobs. Never reset an active lease or source pause."""

from datetime import UTC, datetime

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.retrieval.jobs import EXTRACTED, enqueue
from app.retrieval.provider import layout, profile
from app.services.document_jobs import enqueue_again
from app.services.gem_documents import active_tender, backfill, retry_failed

EXTRACT_RETRY = {
    "storage_unavailable",
    "worker_io_failure",
    "processing_timeout",
    "lease_expired",
    "extractor_exited",
    "invalid_extraction_result",
}
INDEX_RETRY = {
    "embedding_transport",
    "embedding_unavailable",
    "embedding_rate_limit",
    "lease_expired",
}


async def repair(session: AsyncSession, settings: Settings, *, retry: bool) -> dict[str, int]:
    limit = settings.serverless_ingestion_document_limit
    now = datetime.now(UTC)
    versions = (
        select(DocumentVersion.id)
        .join(TenderDocument)
        .join(Tender)
        .where(Tender.source_key == "gem")
        .order_by(
            active_tender(now).desc(), Tender.closes_at.asc().nulls_last(), DocumentVersion.id
        )
    )
    plan = {"retry_download": 0, "retry_extract": 0, "retry_index": 0, "missing_index": 0}
    if retry:
        plan["retry_download"] = await retry_failed(session, limit, settings=settings)
        ids = await session.scalars(
            versions.where(
                DocumentVersion.status == "failed", DocumentVersion.error_code.in_(EXTRACT_RETRY)
            )
            .limit(limit)
            .with_for_update(of=DocumentVersion, skip_locked=True)
        )
        for ident in ids:
            plan["retry_extract"] += int(await enqueue_again(session, ident, reprocess=False))
    else:
        plan.update(
            await backfill(
                session,
                settings,
                max_tenders=limit,
                max_documents=limit,
                include_expired=False,
                dry_run=False,
            )
        )
    if settings.rag_enabled and settings.embedding_available:
        extracted = versions.where(DocumentVersion.status.in_(EXTRACTED))
        if retry:
            jobs = await session.scalars(
                select(IndexJob)
                .where(
                    IndexJob.version_id.in_(extracted.order_by(None)),
                    IndexJob.profile == profile(settings),
                    IndexJob.layout == layout(settings),
                    IndexJob.status == "failed",
                    IndexJob.error_code.in_(INDEX_RETRY),
                    IndexJob.available_at <= now,
                )
                .order_by(IndexJob.available_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            for job in jobs:
                job.status, job.attempts, job.error_code = "queued", 0, None
                plan["retry_index"] += 1
        else:
            for ident in await session.scalars(
                extracted.where(~exists().where(IndexJob.version_id == DocumentVersion.id)).limit(
                    limit
                )
            ):
                plan["missing_index"] += int(await enqueue(session, ident, settings) is not None)
    return plan
