"""Schedule bounded head refreshes and resume the same active-listing backfill."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentAcquisitionState
from app.db.models.tender import IngestionJob
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, GemConnector
from app.services.gem_budget import GeMProgress, locked_state, window_number
from app.services.gem_documents import backfill
from app.services.gem_ingestion import GemRunOptions, run_gem
from app.services.source_ingestion import ConnectorCheckpoint

COORDINATOR_LOCK = "SELECT pg_try_advisory_xact_lock(hashtext('tenderpilot:gem-coordinator'))"


async def latest(session: AsyncSession, stream: str) -> IngestionJob | None:
    rows = await session.scalars(
        select(IngestionJob)
        .where(
            IngestionJob.source_key == GEM.code,
            IngestionJob.connector_checkpoint["stream"].astext == stream,
        )
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(1)
    )
    return rows.one_or_none()


async def queue_missing(session: AsyncSession, settings: Settings) -> dict[str, int]:
    cap = min(
        settings.gem_document_limit,
        settings.serverless_ingestion_document_limit,
        settings.gem_approved_requests_per_day,
        settings.gem_max_batch_bytes // settings.document_max_bytes,
    )
    if not cap or settings.storage_backend != "s3":
        return {"queued": 0, "maximum_download_bytes": 0}
    return await backfill(
        session, settings, max_tenders=cap, max_documents=cap, include_expired=False, dry_run=False
    )


async def coordinate(
    settings: Settings, *, connector_factory: Callable[[], GemConnector] | None = None
) -> dict[str, Any]:
    if not (settings.gem_remote_enabled and settings.gem_budget_ready):
        return {"status": "disabled"}
    engine = create_database_engine(settings)

    def connector() -> GemConnector:
        if connector_factory:
            return connector_factory()
        return GemConnector(authorized=True, settings=settings)

    try:
        async with engine.begin() as lock:
            if not await lock.scalar(text(COORDINATOR_LOCK)):
                return {"status": "run_in_progress"}
            now = datetime.now(UTC)
            slot = window_number(now)
            head_stream = f"scheduled-head:{slot}"
            async with AsyncSession(engine, expire_on_commit=False) as session, session.begin():
                source = await session.get(DocumentAcquisitionState, GEM.code)
                if source is not None:
                    progress = GeMProgress.model_validate(source.coordination)
                    if source.pause_code:
                        return {"status": "source_paused"}
                    if source.next_request_at and source.next_request_at > now:
                        return {
                            "status": "deferred",
                            "error": "retry_not_before",
                            "retry_at": source.next_request_at.isoformat(),
                        }
                    if (
                        progress.last_coordinated
                        and window_number(progress.last_coordinated) == slot
                    ):
                        # Enabling verification mid-window must pick up retained
                        # listings without replaying the GeM listing requests.
                        if settings.gem_verify_auction_pdfs:
                            return {
                                "status": "already_coordinated",
                                **await queue_missing(session, settings),
                            }
                        return {"status": "already_coordinated"}
                head = await latest(session, head_stream)
                previous = await latest(session, "active-backfill")

            totals = dict.fromkeys(
                (
                    "records_fetched",
                    "inserted",
                    "updated",
                    "discovered",
                    "already_stored",
                    "unverified",
                ),
                0,
            )
            invalid_records = 0
            if head is None or head.status != "succeeded":
                scan = await run_gem(
                    settings,
                    connector(),
                    GemRunOptions(
                        max_pages=2,
                        max_records=20,
                        stream=head_stream,
                        resume=head.id if head is not None else None,
                    ),
                )
                for key in totals:
                    totals[key] += getattr(scan, key)
                if scan.status != "succeeded":
                    return {
                        **(totals if totals["records_fetched"] else {}),
                        "status": scan.status,
                        "error": scan.error,
                        **(
                            {"transport_detail": scan.transport_detail}
                            if scan.transport_detail
                            else {}
                        ),
                        **(
                            {"retry_at": scan.retry_not_before.isoformat()}
                            if scan.retry_not_before
                            else {}
                        ),
                    }
                head_next = scan.next_page
                invalid_records = scan.invalid_records
            else:
                head_next = ConnectorCheckpoint.model_validate(head.connector_checkpoint).next_page
                invalid_records = head.records_failed

            cursor = (
                ConnectorCheckpoint.model_validate(previous.connector_checkpoint).next_page
                if previous is not None
                else head_next
            )
            if cursor is not None:
                scan = await run_gem(
                    settings,
                    connector(),
                    GemRunOptions(
                        max_pages=2,
                        max_records=20,
                        stream="active-backfill",
                        start_page=cursor,
                        resume=previous.id if previous else None,
                    ),
                )
                for key in totals:
                    totals[key] += getattr(scan, key)
                if scan.status != "succeeded":
                    return {
                        **(totals if totals["records_fetched"] else {}),
                        "status": scan.status,
                        "error": scan.error,
                        **(
                            {"transport_detail": scan.transport_detail}
                            if scan.transport_detail
                            else {}
                        ),
                        **(
                            {"retry_at": scan.retry_not_before.isoformat()}
                            if scan.retry_not_before
                            else {}
                        ),
                    }
                cursor = scan.next_page
                invalid_records += scan.invalid_records

            async with AsyncSession(engine) as session, session.begin():
                plan = await queue_missing(session, settings)
                state = await locked_state(session)
                progress = GeMProgress.model_validate(state.coordination)
                progress.last_coordinated = now
                state.coordination = progress.model_dump(mode="json")
            if invalid_records:
                return {
                    "status": "partial",
                    "error": "invalid_records",
                    "invalid_records": invalid_records,
                    "backfill_next_page": cursor,
                    **plan,
                    **totals,
                }
            return {"status": "succeeded", "backfill_next_page": cursor, **plan, **totals}
    finally:
        await engine.dispose()
