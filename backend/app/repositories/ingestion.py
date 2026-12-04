from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.tender import IngestionJob, TenderSource
from app.schemas.development import MonitoredSource, SourceMonitor, SourceRun
from app.services.source_ingestion import ConnectorCheckpoint


def summarize(job: IngestionJob) -> SourceRun:
    try:
        saved = (
            ConnectorCheckpoint.model_validate(job.connector_checkpoint)
            if job.connector_checkpoint is not None
            else None
        )
    except ValidationError:
        saved = None

    issue = None
    if job.error_code in {"rate_limited", "retry_not_before"}:
        issue = "rate_limited"
    elif job.error_code == "invalid_records":
        issue = "invalid_records"
    elif job.error_code:
        issue = "run_error"
    return SourceRun(
        id=job.id,
        source_key=job.source_key,
        status=job.status,
        created_at=job.created_at,
        finished_at=job.finished_at,
        duration_seconds=(job.finished_at - job.created_at).total_seconds()
        if job.finished_at
        else None,
        pages_processed=job.pages_processed,
        records_seen=job.records_seen,
        records_inserted=job.records_inserted,
        records_updated=job.records_updated,
        records_skipped=job.records_skipped,
        records_failed=job.records_failed,
        unchanged=max(0, job.records_skipped - saved.duplicates - saved.stale) if saved else None,
        duplicates=saved.duplicates if saved else None,
        last_successful_page=saved.last_successful_page if saved else None,
        next_page=saved.next_page if saved else None,
        retry_not_before=saved.retry_not_before if saved else None,
        issue=issue,
    )


async def read_source_monitor(session: AsyncSession, page: int, page_size: int) -> SourceMonitor:
    sources = await session.execute(
        select(
            TenderSource.key,
            TenderSource.name,
            TenderSource.enabled,
            func.max(IngestionJob.created_at).label("last_attempt"),
            func.max(IngestionJob.finished_at)
            .filter(IngestionJob.status == "succeeded")
            .label("last_success"),
        )
        .outerjoin(IngestionJob, IngestionJob.source_key == TenderSource.key)
        .group_by(TenderSource.key, TenderSource.name, TenderSource.enabled)
        .order_by(TenderSource.key)
    )
    jobs = await session.scalars(
        select(IngestionJob)
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return SourceMonitor(
        sources=[MonitoredSource.model_validate(row) for row in sources.mappings()],
        runs=[summarize(job) for job in jobs],
        page=page,
        page_size=page_size,
        total=await session.scalar(select(func.count()).select_from(IngestionJob)) or 0,
    )
