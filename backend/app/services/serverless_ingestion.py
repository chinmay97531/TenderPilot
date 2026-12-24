"""Bounded multi-stage ingestion cycle for serverless / cron invocations."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any, Literal
from uuid import uuid4

import httpx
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
from app.integrations.tenders.gem_connector import GemConnector
from app.integrations.tenders.gem_http import ProbeError, retry_deadline
from app.retrieval.jobs import process_index
from app.retrieval.provider import EmbeddingError
from app.services.document_jobs import process_one
from app.services.gem_budget import (
    SERVERLESS_LEASE_SECONDS,
    SESSION_PAUSES,
    GeMProgress,
    locked_state,
    reserve,
)
from app.services.gem_coordinator import coordinate
from app.services.gem_documents import enabled as acquisition_enabled
from app.services.gem_documents import run_batch, supported
from app.services.gem_ingestion import check_listing_access
from app.services.gem_recovery import repair
from app.services.ingestion_outcomes import Outcomes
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


async def resume_gem(
    settings: Settings, *, transport: httpx.MockTransport | None = None
) -> dict[str, str]:
    """Recheck only session-token pauses. Never fetch a listing or clear an issuer block."""
    if not settings.gem_remote_enabled or not settings.gem_budget_ready:
        return {"status": "disabled", "error": "access_disabled"}
    engine = create_database_engine(settings)
    owner = f"resume-gem:{uuid4()}"
    try:
        async with AsyncSession(engine) as session, session.begin():
            state = await locked_state(session)
            reason = state.pause_code
            if not reason:
                return {"status": "already_active"}
            if reason not in SESSION_PAUSES:
                return {"status": "still_paused", "error": "source_paused"}
            await check_listing_access(await session.connection())
            until = datetime.now(UTC) + timedelta(seconds=SERVERLESS_LEASE_SECONDS)
            if await acquire_lease(session, owner=owner, until=until) is None:
                return {"status": "lease_conflict"}

        async def reserve_probe() -> None:
            await reserve(engine, settings, session_probe_owner=owner)

        try:
            connector = GemConnector(authorized=True, settings=settings, transport=transport)
            connector.reserve_request = reserve_probe
            failure: ProbeError | None = None
            try:
                # Entering the connector only initializes /all-bids with a fresh cookie jar.
                async with asyncio.timeout(45), connector:
                    pass
            except ProbeError as exc:
                failure = exc
            except TimeoutError:
                failure = ProbeError("GeM session check timed out.", code="timeout")

            async with AsyncSession(engine) as session, session.begin():
                state = await locked_state(session)
                progress = GeMProgress.model_validate(state.coordination)
                now = datetime.now(UTC)
                if not progress.holds_lease(owner, now) or state.pause_code != reason:
                    return {"status": "still_paused", "error": "state_changed"}
                if failure:
                    if failure.code == "access_restricted":
                        state.pause_code = failure.code
                    elif failure.code not in {
                        "daily_request_budget",
                        "retry_not_before",
                        "source_paused",
                    }:
                        state.next_request_at = max(
                            now + timedelta(seconds=60),
                            retry_deadline(failure.retry_after) or now,
                            state.next_request_at or now,
                        )
                    return {"status": "still_paused", "error": failure.code}
                if state.next_request_at and state.next_request_at > now:
                    return {"status": "still_paused", "error": "retry_not_before"}
                await check_listing_access(await session.connection())
                state.pause_code = None
                return {"status": "resumed"}
        finally:
            async with AsyncSession(engine) as session, session.begin():
                await release_lease(session, owner=owner)
    except ProbeError as exc:
        return {"status": "still_paused", "error": exc.code}
    finally:
        await engine.dispose()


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


async def extract_until_idle(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    deadline: float,
    stages: list[dict[str, Any]],
    *,
    gem_only: bool = False,
) -> int:
    report = Outcomes()
    try:
        for _ in range(settings.serverless_ingestion_document_limit):
            if remaining(deadline) <= RESERVE_SECONDS + 10:
                report.blocked = "time_budget"
                break
            if not await process_one(sessions, settings, report=report, gem_only=gem_only):
                break
    except asyncio.CancelledError:
        stages.append(report.summary("extract", "interrupted"))
        raise
    stages.append(report.summary("extract"))
    return report.completed


async def index_until_blocked(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    deadline: float,
    stages: list[dict[str, Any]],
    *,
    gem_only: bool = False,
) -> tuple[int, str | None]:
    indexed = 0
    report = Outcomes()
    try:
        while (
            indexed < settings.serverless_ingestion_document_limit
            and remaining(deadline) > RESERVE_SECONDS + 10
        ):
            if not await process_index(
                sessions, settings, report_errors=True, report=report, gem_only=gem_only
            ):
                break
            indexed += 1
    except asyncio.CancelledError:
        report.completed = indexed
        stages.append(report.summary("index", "interrupted"))
        raise
    except EmbeddingError as exc:
        report.completed = indexed
        stages.append(
            {
                **asdict(report),
                "stage": "index",
                "documents": indexed,
                "status": "deferred" if exc.retryable and not report.failed else "error",
                "error_code": exc.code,
                "retry_at": exc.not_before.isoformat() if exc.not_before else None,
            }
        )
        return indexed, exc.code
    report.completed = indexed
    if remaining(deadline) <= RESERVE_SECONDS + 10:
        report.blocked = "time_budget"
    stages.append(report.summary("index"))
    return indexed, None


async def run_cycle(
    settings: Settings,
    *,
    trigger: str = "manual",
    engine: AsyncEngine | None = None,
    transport: Any | None = None,
    mode: Literal["run", "backfill", "retry", "fetch"] = "run",
) -> dict[str, Any]:
    if mode == "fetch" and not (acquisition_enabled(settings) and settings.gem_budget_ready):
        return {
            "status": "disabled",
            "mode": mode,
            "stop_reason": "acquisition_disabled",
            "stages": [],
        }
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

        acquired = extracted = indexed = analyzed = 0
        listing_error = index_error = None
        downloads = Outcomes()
        no_links = False
        watchdog = asyncio.timeout(max(0, deadline - monotonic() - RESERVE_SECONDS))
        try:
            async with watchdog:
                # Finish independent queued work even when the listing source is unavailable.
                recovery = mode in {"backfill", "retry"}
                limit = settings.serverless_ingestion_document_limit
                can_acquire = acquisition_enabled(settings) and (
                    transport is not None or settings.gem_budget_ready
                )
                if recovery:
                    stages.append({"stage": "coordinate", "result": {"status": "skipped"}})
                    if can_acquire:
                        async with sessions.begin() as session:
                            plan = await repair(session, settings, retry=mode == "retry")
                        stages.append({"stage": mode, "result": plan})
                    else:
                        stages.append({"stage": mode, "status": "disabled"})
                elif remaining(deadline) > RESERVE_SECONDS + 30:
                    if settings.gem_remote_enabled and settings.gem_budget_ready:
                        result = await coordinate(settings)
                        stages.append({"stage": "coordinate", "result": result})
                        if result.get("error") == "retry_not_before":
                            result["status"] = "deferred"
                            listing_error = "retry_not_before"
                        elif result["status"] in {
                            "failed",
                            "partial",
                            "source_paused",
                            "run_in_progress",
                        }:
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

                attempts = 0
                if (
                    can_acquire
                    and stop_reason == "completed"
                    and remaining(deadline) > RESERVE_SECONDS + 20
                ):
                    while attempts < limit and remaining(deadline) > RESERVE_SECONDS + 15:
                        chunk_settings = settings.model_copy(
                            update={
                                "gem_document_batch_size": min(
                                    settings.gem_document_batch_size, limit - attempts
                                )
                            }
                        )
                        processed = await run_batch(
                            engine,
                            chunk_settings,
                            scheduled=trigger == "cron",
                            transport=transport,
                            require_lease_owner=owner,
                            report=downloads,
                            retry_only=mode == "retry",
                            deadline=deadline - RESERVE_SECONDS - 2,
                        )
                        attempts += processed
                        if not processed or downloads.blocked:
                            break
                elif can_acquire:
                    downloads.blocked = "time_budget"
                acquired = downloads.completed
                metadata = stages[0].get("result", {})
                no_links = bool(
                    metadata.get("unverified") and not metadata.get("discovered") and not attempts
                )
                if no_links and can_acquire and not downloads.blocked:
                    downloads.blocked = "no_verified_links"
                stages.append(
                    {
                        **downloads.summary("acquire", None if can_acquire else "disabled"),
                        "attempts": attempts,
                    }
                )

                if mode != "fetch" and stop_reason == "completed":
                    extracted = await extract_until_idle(
                        sessions, settings, deadline, stages, gem_only=recovery
                    )
                elif mode != "fetch":
                    stages.append({"stage": "extract", "status": "skipped_budget", "documents": 0})
                if (
                    stop_reason == "completed"
                    and mode != "fetch"
                    and settings.rag_enabled
                    and settings.embedding_available
                ):
                    indexed, index_error = await index_until_blocked(
                        sessions, settings, deadline, stages, gem_only=recovery
                    )
                elif mode != "fetch":
                    stages.append(
                        {
                            "stage": "index",
                            "status": "disabled"
                            if stop_reason == "completed"
                            else "skipped_budget",
                            "documents": 0,
                        }
                    )

                while (
                    stop_reason == "completed"
                    and mode == "run"
                    and analyzed < limit
                    and settings.ai_enabled
                    and not (
                        settings.ai_provider == "gemini"
                        and settings.rag_provider == "gemini"
                        and index_error
                        in {
                            "embedding_rate_limit",
                            "operator_paused",
                            "embedding_budget_unavailable",
                        }
                    )
                    and remaining(deadline) > RESERVE_SECONDS + 15
                ):
                    if not await process_analysis(sessions, settings):
                        break
                    analyzed += 1
                if analyzed:
                    stages.append({"stage": "analyze", "documents": analyzed})

                if mode == "run" and remaining(deadline) >= TAIL_SECONDS:
                    from app.alerts.service import dispatch_alerts as deliver

                    alerts = await deliver(sessions)
                    stages.append({"stage": "alerts", "created": alerts})
                    from app.accounts.avatars import available, clean_avatars

                    if available(settings):
                        await clean_avatars(settings, sessions)
                        stages.append({"stage": "avatars", "status": "ok"})
                elif mode == "run":
                    if stop_reason == "completed":
                        stop_reason = "time_budget"
                    stages.append({"stage": "alerts", "status": "skipped_budget"})

                if remaining(deadline) <= RESERVE_SECONDS and stop_reason == "completed":
                    stop_reason = "time_budget"

        except TimeoutError:
            if not watchdog.expired():
                raise
            stop_reason = "time_budget"
            acquired = downloads.completed
            for stage in stages:
                if stage["stage"] == "extract":
                    extracted = stage["documents"]
                if stage["stage"] == "index":
                    indexed = stage["documents"]
            stages.append({"stage": "cycle", "status": "time_budget"})

        async with sessions.begin() as session:
            remaining_queues = await queue_counts(session)

        finished = datetime.now(UTC)
        partial = bool(
            listing_error
            or index_error
            or no_links
            or (not can_acquire and (recovery or bool(settings.gem_remote_enabled)))
            or any(
                stage.get("errors") or stage.get("ocr") or stage.get("blocked") for stage in stages
            )
        )
        if stop_reason == "completed" and partial:
            if listing_error == "retry_not_before":
                stop_reason = "source_cooldown"
            elif listing_error:
                stop_reason = "listing_failed"
            else:
                stop_reason = index_error or downloads.blocked or "document_issues"
        summary: dict[str, Any] = {
            "status": "partial"
            if partial
            else ("ok" if stop_reason == "completed" else stop_reason),
            "mode": mode,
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
            "url": url if supported(url) else "withheld",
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
        extracted = await extract_until_idle(sessions, settings, deadline, stages)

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
            "status": "partial"
            if any(stage.get("errors") or stage.get("ocr") for stage in stages)
            else "ok"
            if stop_reason == "completed"
            else stop_reason,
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
            IngestionJob.connector_checkpoint["transport_detail"].astext.label("transport_detail"),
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
    listings = [dict(row) for row in history.mappings()]
    latest = listings[0] if listings else {}
    health = "healthy"
    if metrics.pause_reason in SESSION_PAUSES:
        health = "session_paused"
    elif metrics.pause_reason or latest.get("error_code") == "access_restricted":
        health = "access_restricted"
    elif latest.get("status") == "failed" or (
        metrics.failed_downloads and not metrics.last_download
    ):
        health = "failed"
    elif metrics.last_sync and now - metrics.last_sync > timedelta(hours=36):
        health = "delayed"
    elif (
        not metrics.enabled
        or not metrics.last_sync
        or not metrics.last_download
        or not metrics.last_extraction
        or latest.get("records_failed")
        or metrics.failed_downloads
        or metrics.pending_downloads
        or metrics.eligible_remaining
        or metrics.unverified_links
        or metrics.ocr_required
        or queues["failed_extraction"]
        or queues["pending_extraction"]
        or (
            settings.rag_enabled
            and (not metrics.last_indexed or queues["failed_index"] or metrics.pending_embeddings)
        )
    ):
        health = "partial"
    return {
        "listing_history": listings,
        "health": health,
        "timestamps": {
            "metadata_attempt": latest.get("created_at"),
            "metadata_success": metrics.last_sync,
            "download_attempt": metrics.last_download_attempt,
            "download_success": metrics.last_download,
            "extraction_success": metrics.last_extraction,
            "index_success": metrics.last_indexed,
        },
        "verified_links": metrics.verified_references,
        "unverified_links": metrics.unverified_links,
        "auction_verification_enabled": settings.gem_verify_auction_pdfs and metrics.enabled,
        "ocr_required": metrics.ocr_required,
        "failed_extraction": queues["failed_extraction"],
        "embedding_enabled": settings.rag_enabled and settings.embedding_available,
        "storage_backend": settings.storage_backend,
        "cooldown_until": metrics.next_request
        if metrics.next_request and metrics.next_request > now
        else None,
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
