"""Bounded multi-stage ingestion cycle for serverless / cron invocations."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.jobs import process_one as process_analysis
from app.core.config import Settings
from app.db.models.document import DocumentAcquisition, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.session import create_database_engine
from app.retrieval.jobs import process_index
from app.services.document_jobs import process_one
from app.services.gem_budget import SERVERLESS_LEASE_SECONDS, GeMProgress, locked_state
from app.services.gem_coordinator import coordinate
from app.services.gem_documents import enabled as acquisition_enabled
from app.services.gem_documents import run_batch
from app.services.tender_ingestion import ingest_gem_snapshot

logger = logging.getLogger(__name__)
RESERVE_SECONDS = 15
TAIL_SECONDS = 20


class LeaseConflict(RuntimeError):
    """Another serverless or acquisition cycle still holds the lease."""


def remaining(deadline: float) -> float:
    return deadline - monotonic()


async def acquire_lease(
    session: AsyncSession, *, owner: str, until: datetime
) -> GeMProgress | None:
    state = await locked_state(session)
    progress = GeMProgress.model_validate(state.coordination)
    now = datetime.now(UTC)
    if (
        progress.serverless_lease_owner
        and progress.serverless_lease_until
        and progress.serverless_lease_until > now
        and progress.serverless_lease_owner != owner
    ):
        return None
    progress.serverless_lease_owner = owner
    progress.serverless_lease_until = until
    state.coordination = progress.model_dump(mode="json")
    return progress


async def release_lease(
    session: AsyncSession,
    *,
    owner: str,
    summary: dict[str, Any] | None = None,
) -> None:
    state = await locked_state(session)
    progress = GeMProgress.model_validate(state.coordination)
    if progress.serverless_lease_owner == owner:
        progress.serverless_lease_owner = None
        progress.serverless_lease_until = None
    if summary is not None:
        progress.last_serverless_run = summary
    state.coordination = progress.model_dump(mode="json")


async def queue_counts(session: AsyncSession) -> dict[str, int]:
    downloads = dict(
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
    versions = dict(
        (
            await session.execute(
                select(DocumentVersion.status, func.count()).group_by(DocumentVersion.status)
            )
        )
        .tuples()
        .all()
    )
    indexes = dict(
        (await session.execute(select(IndexJob.status, func.count()).group_by(IndexJob.status)))
        .tuples()
        .all()
    )
    return {
        "pending_downloads": downloads.get("queued", 0) + downloads.get("fetching", 0),
        "failed_downloads": downloads.get("failed", 0),
        "pending_extraction": versions.get("queued", 0) + versions.get("processing", 0),
        "failed_extraction": versions.get("failed", 0),
        "pending_index": indexes.get("queued", 0)
        + indexes.get("chunking", 0)
        + indexes.get("embedding", 0),
        "failed_index": indexes.get("failed", 0),
    }


async def run_cycle(
    settings: Settings,
    *,
    trigger: str = "manual",
    engine: AsyncEngine | None = None,
    transport: Any | None = None,
) -> dict[str, Any]:
    owner = f"{trigger}:{uuid4()}"
    started = datetime.now(UTC)
    deadline = monotonic() + settings.serverless_ingestion_time_budget_seconds
    stages: list[dict[str, Any]] = []
    stop_reason = "completed"
    owned_engine = engine is None
    if owned_engine:
        engine = create_database_engine(settings)
    assert engine is not None
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    lease_until = started + timedelta(seconds=SERVERLESS_LEASE_SECONDS)

    try:
        async with sessions.begin() as session:
            progress = await acquire_lease(session, owner=owner, until=lease_until)
            if progress is None:
                raise LeaseConflict("serverless_lease_held")

        # Coordinate listings or snapshot ingest.
        if remaining(deadline) > RESERVE_SECONDS + 30:
            if settings.gem_remote_enabled and settings.gem_budget_ready:
                result = await coordinate(settings)
                stages.append({"stage": "coordinate", "result": result})
            elif settings.fetch_data and settings.gem_snapshot_path is not None:
                snapshot = await ingest_gem_snapshot(settings, settings.gem_snapshot_path)
                stages.append(
                    {
                        "stage": "snapshot",
                        "result": {
                            "job_id": str(snapshot.job_id),
                            "seen": snapshot.seen,
                            "changed": snapshot.changed,
                        },
                    }
                )
            else:
                stages.append({"stage": "coordinate", "result": {"status": "disabled"}})
        else:
            stop_reason = "time_budget"
            stages.append({"stage": "coordinate", "result": {"status": "skipped_budget"}})

        acquired = 0
        if (
            stop_reason == "completed"
            and remaining(deadline) > RESERVE_SECONDS + 20
            and acquisition_enabled(settings)
            and (transport is not None or settings.gem_budget_ready)
        ):
            # gem_document_batch_size max is 5; drain in chunks up to the serverless limit.
            limit = settings.serverless_ingestion_document_limit
            while acquired < limit and remaining(deadline) > RESERVE_SECONDS + 15:
                chunk = min(5, limit - acquired)
                chunk_settings = settings.model_copy(update={"gem_document_batch_size": chunk})
                processed = await run_batch(
                    engine,
                    chunk_settings,
                    scheduled=trigger == "cron",
                    transport=transport,
                    require_lease_owner=owner,
                )
                acquired += processed
                if processed == 0:
                    break
            stages.append({"stage": "acquire", "documents": acquired})
        elif acquisition_enabled(settings):
            stages.append({"stage": "acquire", "documents": 0, "status": "skipped"})

        extracted = indexed = analyzed = 0
        while stop_reason == "completed" and remaining(deadline) > RESERVE_SECONDS + 10:
            if not await process_one(sessions, settings):
                break
            extracted += 1
        if extracted:
            stages.append({"stage": "extract", "documents": extracted})

        while (
            stop_reason == "completed"
            and settings.rag_enabled
            and settings.embedding_available
            and remaining(deadline) > RESERVE_SECONDS + 10
        ):
            if not await process_index(sessions, settings):
                break
            indexed += 1
        if indexed:
            stages.append({"stage": "index", "documents": indexed})

        while (
            stop_reason == "completed"
            and settings.ai_enabled
            and remaining(deadline) > RESERVE_SECONDS + 15
        ):
            if not await process_analysis(sessions, settings):
                break
            analyzed += 1
        if analyzed:
            stages.append({"stage": "analyze", "documents": analyzed})

        if remaining(deadline) >= TAIL_SECONDS:
            from app.alerts.service import dispatch_alerts as deliver

            alerts = await deliver(sessions)
            stages.append({"stage": "alerts", "created": alerts})
            from app.accounts.avatars import available, clean_avatars

            if available(settings):
                await clean_avatars(settings, sessions)
                stages.append({"stage": "avatars", "status": "ok"})
        else:
            if stop_reason == "completed":
                stop_reason = "time_budget"
            stages.append({"stage": "alerts", "status": "skipped_budget"})

        if remaining(deadline) <= RESERVE_SECONDS and stop_reason == "completed":
            stop_reason = "time_budget"

        async with sessions.begin() as session:
            remaining_queues = await queue_counts(session)

        finished = datetime.now(UTC)
        summary: dict[str, Any] = {
            "status": "ok" if stop_reason == "completed" else stop_reason,
            "trigger": trigger,
            "owner": owner,
            "started_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "duration_seconds": round((finished - started).total_seconds(), 2),
            "stop_reason": stop_reason,
            "stages": stages,
            "acquired": acquired,
            "extracted": extracted,
            "indexed": indexed,
            "analyzed": analyzed,
            "remaining": remaining_queues,
            "execution_mode": settings.ingestion_execution_mode,
        }
        async with sessions.begin() as session:
            await release_lease(session, owner=owner, summary=summary)
        return summary
    except LeaseConflict:
        return {
            "status": "lease_conflict",
            "trigger": trigger,
            "execution_mode": settings.ingestion_execution_mode,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "stop_reason": "lease_conflict",
            "stages": [],
        }
    except Exception:
        logger.exception("serverless_ingestion.failed")
        failure = {
            "status": "failed",
            "trigger": trigger,
            "owner": owner,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "stop_reason": "error",
            "stages": stages,
            "execution_mode": settings.ingestion_execution_mode,
        }
        try:
            async with sessions.begin() as session:
                await release_lease(session, owner=owner, summary=failure)
        except Exception:
            logger.exception("serverless_ingestion.release_failed")
        raise
    finally:
        if owned_engine:
            await engine.dispose()


async def failed_download_samples(session: AsyncSession, *, limit: int = 8) -> list[dict[str, str]]:
    """Return recent failed acquisitions with tender reference and error code."""
    from app.db.models.tender import Tender, TenderDocument
    from app.integrations.tenders.gem import SOURCE_KEY

    rows = (
        await session.execute(
            select(
                Tender.reference_number,
                DocumentAcquisition.error_code,
                TenderDocument.url,
            )
            .join(TenderDocument, TenderDocument.id == DocumentAcquisition.document_id)
            .join(Tender, Tender.id == TenderDocument.tender_id)
            .where(
                Tender.source_key == SOURCE_KEY,
                DocumentAcquisition.status == "failed",
                DocumentAcquisition.error_code.is_not(None),
            )
            .order_by(DocumentAcquisition.available_at.desc().nulls_last())
            .limit(limit)
        )
    ).all()
    return [
        {
            "reference_number": reference,
            "error_code": error_code or "unknown",
            "url": url,
        }
        for reference, error_code, url in rows
    ]


async def read_status(
    session: AsyncSession, settings: Settings, cache: Any | None = None
) -> dict[str, Any]:
    from app.db.models.document import DocumentAcquisitionState
    from app.integrations.tenders.gem import SOURCE_KEY
    from app.repositories.acquisition_metrics import read_acquisition_metrics

    metrics = await read_acquisition_metrics(session, settings, cache)
    state = await session.get(DocumentAcquisitionState, SOURCE_KEY)
    progress = GeMProgress.model_validate(state.coordination if state else {})
    now = datetime.now(UTC)
    lease_active = bool(
        progress.serverless_lease_owner
        and progress.serverless_lease_until
        and progress.serverless_lease_until > now
    )
    budget_exhausted = (
        metrics.daily_request_limit > 0
        and metrics.daily_http_requests >= metrics.daily_request_limit
    )
    return {
        "execution_mode": settings.ingestion_execution_mode,
        "document_limit": settings.serverless_ingestion_document_limit,
        "time_budget_seconds": settings.serverless_ingestion_time_budget_seconds,
        "fetch_data": settings.fetch_data,
        "gem_live_authorized": settings.gem_live_authorized,
        "gem_budget_ready": settings.gem_budget_ready,
        "lease_active": lease_active,
        "lease_owner": progress.serverless_lease_owner if lease_active else None,
        "lease_until": progress.serverless_lease_until.isoformat()
        if lease_active and progress.serverless_lease_until
        else None,
        "last_run": progress.last_serverless_run,
        "last_coordinated": metrics.last_coordinated.isoformat()
        if metrics.last_coordinated
        else None,
        "remaining_documents": metrics.eligible_remaining,
        "pending_downloads": metrics.pending_downloads,
        "failed_downloads": metrics.failed_downloads,
        "pending_embeddings": metrics.pending_embeddings,
        "quota_paused": metrics.quota_paused,
        "daily_http_requests": metrics.daily_http_requests,
        "daily_request_limit": metrics.daily_request_limit,
        "pause_reason": metrics.pause_reason,
        "acquisition_enabled": metrics.enabled,
        "budget_exhausted": budget_exhausted,
        "recent_errors": metrics.recent_errors,
        "failed_samples": await failed_download_samples(session),
    }
