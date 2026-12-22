"""Bounded multi-stage ingestion cycle for serverless / cron invocations."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.ai.gemini_quota import (
    clear_operator_embed_pause,
    operator_embed_paused,
    quota_key_prefix,
    set_operator_embed_pause,
)
from app.ai.jobs import process_one as process_analysis
from app.core.cache import create_cache
from app.core.config import Settings
from app.db.models.document import DocumentAcquisition, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.session import create_database_engine
from app.retrieval.jobs import process_index
from app.retrieval.provider import EmbeddingError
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


async def index_until_blocked(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    deadline: float,
    stages: list[dict[str, Any]],
) -> tuple[int, str | None]:
    indexed = 0
    try:
        while remaining(deadline) > RESERVE_SECONDS + 10:
            if not await process_index(sessions, settings, report_errors=True):
                break
            indexed += 1
    except EmbeddingError as exc:
        stages.append(
            {
                "stage": "index",
                "documents": indexed,
                "status": "deferred" if exc.retryable else "error",
                "error_code": exc.code,
                "retry_at": exc.not_before.isoformat() if exc.not_before else None,
            }
        )
        return indexed, exc.code
    stages.append({"stage": "index", "documents": indexed, "status": "ok" if indexed else "idle"})
    return indexed, None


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

        # Finish independent queued work even when the listing source is unavailable.
        listing_error = None
        index_error = None
        if remaining(deadline) > RESERVE_SECONDS + 30:
            if settings.gem_remote_enabled and settings.gem_budget_ready:
                result = await coordinate(settings)
                stages.append({"stage": "coordinate", "result": result})
                if result["status"] in {"failed", "partial", "source_paused"}:
                    listing_error = result.get("error") or result["status"]
                    logger.warning("gem.listing_failed code=%s", listing_error)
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

        if stop_reason == "completed" and settings.rag_enabled and settings.embedding_available:
            indexed, index_error = await index_until_blocked(sessions, settings, deadline, stages)

        while (
            stop_reason == "completed"
            and settings.ai_enabled
            and not (
                settings.ai_provider == "gemini"
                and settings.rag_provider == "gemini"
                and index_error
                in {"embedding_rate_limit", "operator_paused", "embedding_budget_unavailable"}
            )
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
        partial = bool(listing_error or index_error)
        if stop_reason == "completed" and partial:
            stop_reason = "listing_failed" if listing_error else str(index_error)
        summary: dict[str, Any] = {
            "status": "partial"
            if partial
            else ("ok" if stop_reason == "completed" else stop_reason),
            "listing_error": listing_error,
            "index_error": index_error,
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


async def recent_index_error_counts(session: AsyncSession) -> dict[str, int]:
    rows = (
        await session.execute(
            select(IndexJob.error_code, func.count())
            .where(
                IndexJob.error_code.is_not(None),
                IndexJob.status.in_(("failed", "queued", "chunking", "embedding")),
            )
            .group_by(IndexJob.error_code)
            .order_by(func.count().desc())
            .limit(10)
        )
    ).all()
    return {code: count for code, count in rows if code}


async def failed_index_samples(session: AsyncSession, *, limit: int = 8) -> list[dict[str, str]]:
    """Return recent failed or rate-limited index jobs with tender reference."""
    from app.db.models.tender import Tender, TenderDocument

    rows = (
        await session.execute(
            select(
                Tender.reference_number,
                IndexJob.error_code,
                IndexJob.status,
                DocumentVersion.id,
            )
            .join(DocumentVersion, DocumentVersion.id == IndexJob.version_id)
            .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
            .join(Tender, Tender.id == TenderDocument.tender_id)
            .where(IndexJob.error_code.is_not(None))
            .order_by(IndexJob.available_at.desc().nulls_last())
            .limit(limit)
        )
    ).all()
    return [
        {
            "reference_number": reference,
            "error_code": error_code or "unknown",
            "status": status,
            "version_id": str(version_id),
        }
        for reference, error_code, status, version_id in rows
    ]


async def gemini_quota_paused(settings: Settings, cache: Any | None) -> bool | None:
    if settings.gemini_api_key is None or cache is None:
        return None
    try:
        return bool(await cache.exists(quota_key_prefix(settings.gemini_api_key) + ":quota"))
    except Exception:  # noqa: BLE001 - status should remain available if cache is down
        return None


async def embeddings_operator_paused(settings: Settings, cache: Any | None) -> bool | None:
    if settings.gemini_api_key is None or cache is None:
        return None
    try:
        return await operator_embed_paused(cache, settings.gemini_api_key)
    except Exception:  # noqa: BLE001 - status should remain available if cache is down
        return None


async def pause_embeddings(settings: Settings) -> dict[str, Any]:
    if settings.gemini_api_key is None:
        return {"status": "unavailable", "embeddings_operator_paused": None}
    cache = create_cache(settings)
    try:
        await set_operator_embed_pause(cache, settings.gemini_api_key)
        return {"status": "paused", "embeddings_operator_paused": True}
    finally:
        await cache.aclose()


async def resume_embeddings(settings: Settings) -> dict[str, Any]:
    if settings.gemini_api_key is None:
        return {"status": "unavailable", "embeddings_operator_paused": None}
    cache = create_cache(settings)
    try:
        await clear_operator_embed_pause(cache, settings.gemini_api_key)
        return {"status": "resumed", "embeddings_operator_paused": False}
    finally:
        await cache.aclose()


async def run_embed_cycle(
    settings: Settings,
    *,
    trigger: str = "admin",
    engine: AsyncEngine | None = None,
) -> dict[str, Any]:
    """Lease and run extract + index only (no GeM listing/acquire)."""
    owner = f"embed:{trigger}:{uuid4()}"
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
    quota_paused: bool | None = None
    operator_paused: bool | None = None

    try:
        cache = create_cache(settings)
        try:
            operator_paused = await embeddings_operator_paused(settings, cache)
        finally:
            await cache.aclose()
        if operator_paused:
            async with sessions.begin() as session:
                remaining_queues = await queue_counts(session)
            finished = datetime.now(UTC)
            return {
                "status": "operator_paused",
                "trigger": trigger,
                "owner": owner,
                "started_at": started.isoformat(),
                "finished_at": finished.isoformat(),
                "duration_seconds": round((finished - started).total_seconds(), 2),
                "stop_reason": "operator_paused",
                "stages": [{"stage": "index", "documents": 0, "status": "operator_paused"}],
                "acquired": 0,
                "extracted": 0,
                "indexed": 0,
                "analyzed": 0,
                "remaining": remaining_queues,
                "quota_paused": None,
                "embeddings_operator_paused": True,
                "execution_mode": settings.ingestion_execution_mode,
                "mode": "embed",
            }

        async with sessions.begin() as session:
            progress = await acquire_lease(session, owner=owner, until=lease_until)
            if progress is None:
                raise LeaseConflict("serverless_lease_held")

        extracted = indexed = 0
        while stop_reason == "completed" and remaining(deadline) > RESERVE_SECONDS + 10:
            if not await process_one(sessions, settings):
                break
            extracted += 1
        if extracted:
            stages.append({"stage": "extract", "documents": extracted})

        if not settings.rag_enabled or not settings.embedding_available:
            stop_reason = "embeddings_disabled"
            stages.append({"stage": "index", "documents": 0, "status": "disabled"})
        else:
            indexed, index_error = await index_until_blocked(sessions, settings, deadline, stages)
            if index_error:
                stop_reason = index_error

            cache = create_cache(settings)
            try:
                quota_paused = await gemini_quota_paused(settings, cache)
                operator_paused = await embeddings_operator_paused(settings, cache)
            finally:
                await cache.aclose()
            if operator_paused and stop_reason == "completed":
                stop_reason = "operator_paused"
            elif quota_paused and stop_reason == "completed":
                stop_reason = "embedding_rate_limit"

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
            "acquired": 0,
            "extracted": extracted,
            "indexed": indexed,
            "analyzed": 0,
            "remaining": remaining_queues,
            "quota_paused": quota_paused,
            "embeddings_operator_paused": operator_paused,
            "execution_mode": settings.ingestion_execution_mode,
            "mode": "embed",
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
            "mode": "embed",
        }
    except Exception:
        logger.exception("serverless_embed_cycle.failed")
        failure = {
            "status": "failed",
            "trigger": trigger,
            "owner": owner,
            "started_at": started.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "stop_reason": "error",
            "stages": stages,
            "execution_mode": settings.ingestion_execution_mode,
            "mode": "embed",
        }
        try:
            async with sessions.begin() as session:
                await release_lease(session, owner=owner, summary=failure)
        except Exception:
            logger.exception("serverless_embed_cycle.release_failed")
        raise
    finally:
        if owned_engine:
            await engine.dispose()


async def read_status(
    session: AsyncSession, settings: Settings, cache: Any | None = None
) -> dict[str, Any]:

    from app.db.models.document import DocumentAcquisitionState
    from app.db.models.tender import IngestionJob
    from app.integrations.tenders.gem import SOURCE_KEY
    from app.repositories.acquisition_metrics import read_acquisition_metrics

    history = await session.execute(
        select(
            IngestionJob.created_at,
            IngestionJob.finished_at,
            IngestionJob.status,
            IngestionJob.records_seen,
            IngestionJob.records_failed,
            IngestionJob.error_code,
        )
        .where(IngestionJob.source_key == SOURCE_KEY)
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(10)
    )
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
    queues = await queue_counts(session)
    return {
        "listing_history": [dict(row) for row in history.mappings()],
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
        "pending_extraction": queues["pending_extraction"],
        "pending_embeddings": metrics.pending_embeddings,
        "failed_embeddings": queues["failed_index"],
        "quota_paused": metrics.quota_paused,
        "embeddings_operator_paused": await embeddings_operator_paused(settings, cache),
        "daily_http_requests": metrics.daily_http_requests,
        "daily_request_limit": metrics.daily_request_limit,
        "pause_reason": metrics.pause_reason,
        "acquisition_enabled": metrics.enabled,
        "budget_exhausted": budget_exhausted,
        "recent_errors": metrics.recent_errors,
        "failed_samples": await failed_download_samples(session),
        "recent_index_errors": await recent_index_error_counts(session),
        "failed_index_samples": await failed_index_samples(session),
    }
