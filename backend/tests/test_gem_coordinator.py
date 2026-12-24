import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from test_gem_bounded_ingestion import listing, mock_connector, record
from test_integration import isolated_settings as isolated_settings

from app.db.models.document import DocumentAcquisitionState
from app.db.models.tender import IngestionJob, Tender
from app.db.session import create_database_engine
from app.integrations.tenders.gem_http import ProbeError
from app.services.gem_budget import Batch, GeMProgress, locked_state, reserve, window_number
from app.services.gem_coordinator import coordinate
from app.services.serverless_ingestion import read_status, resume_gem
from app.workers.celery_app import create_celery

pytestmark = pytest.mark.integration


def configured(base, **overrides):
    return base.model_copy(
        update={
            "fetch_data": True,
            "gem_live_authorized": True,
            "gem_approved_requests_per_day": 50,
            "gem_approved_documents_per_batch": 1000,
            "gem_approved_request_delay_seconds": 0.00001,
            "gem_document_request_delay_seconds": 0,
            "gem_sync_interval_seconds": 14400,
            **overrides,
        }
    )


async def test_shared_concurrent_budget_and_rollover(isolated_settings):
    cfg = configured(isolated_settings, gem_max_batch_bytes=100_000_000, document_max_bytes=10_000)
    engine = create_database_engine(cfg)
    now = datetime.now(UTC)
    window = window_number(now)
    try:
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            state.coordination = GeMProgress(
                batch=Batch(window=window, documents={str(n) for n in range(999)}),
            ).model_dump(mode="json")
        jobs = await asyncio.gather(
            reserve(engine, cfg, document="one"),
            reserve(engine, cfg, document="two"),
            return_exceptions=True,
        )
        assert sum(job is None for job in jobs) == 1
        error = next(job for job in jobs if job is not None)
        assert isinstance(error, ProbeError) and error.code == "batch_document_budget"
        limited = configured(
            isolated_settings, document_max_bytes=10_000, gem_max_batch_bytes=15_000
        )
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            progress = GeMProgress.model_validate(state.coordination)
            assert len(progress.batch.documents) == 1000
            previous_document = next(iter(progress.batch.documents))
        with pytest.raises(ProbeError, match="byte budget") as error:
            await reserve(engine, limited, document=previous_document)
        assert error.value.code == "batch_byte_budget"
        with pytest.raises(ProbeError, match="Daily"):
            await reserve(engine, cfg.model_copy(update={"gem_approved_requests_per_day": 1}))
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            progress = GeMProgress.model_validate(state.coordination)
            progress.batch.window -= 1
            progress.day = (now - timedelta(days=1)).date().isoformat()
            state.coordination = progress.model_dump(mode="json")
        await reserve(engine, cfg, document="new-window")
        async with AsyncSession(engine) as db, db.begin():
            progress = GeMProgress.model_validate((await locked_state(db)).coordination)
            assert progress.previous_batch is not None
            assert len(progress.previous_batch.documents) == 1000
            assert progress.batch.documents == {"new-window"}
            assert progress.daily_requests == 1 and progress.total_requests == 2
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_schedule_preserves_cursor_and_terminates_backfill(isolated_settings):
    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)
    now = datetime.now(UTC)
    pages = []

    async def api(page):
        pages.append(page)
        start = (page - 1) * 10
        return listing(
            page, [record(920000 + index) for index in range(start, min(42, start + 10))], total=42
        )

    def factory():
        return mock_connector(api)

    try:
        first = await coordinate(cfg, connector_factory=factory)
        assert first["status"] == "succeeded" and first["backfill_next_page"] == 5
        assert pages == [1, 2, 3, 4]
        assert (await coordinate(cfg, connector_factory=factory))["status"] == "already_coordinated"
        for shift, expected in ((1, [1, 2, 5]), (2, [1, 2])):

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None, offset=shift):
                    return now + timedelta(hours=4 * offset)

            pages.clear()
            with patch("app.services.gem_coordinator.datetime", Clock):
                result = await coordinate(cfg, connector_factory=factory)
            assert result["status"] == "succeeded" and result["backfill_next_page"] is None
            assert pages == expected
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(Tender).where(Tender.provider_external_id.like("9200%")))
            await db.execute(
                delete(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                    | (IngestionJob.connector_checkpoint["stream"].astext == "active-backfill")
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_beat_schedule_requires_configured_source_limits(isolated_settings):
    cfg = configured(isolated_settings, storage_backend="s3")
    celery = create_celery(cfg)
    disabled = create_celery(cfg.model_copy(update={"gem_approved_requests_per_day": 0}))
    try:
        beat = celery.conf.beat_schedule
        assert beat["sync-gem"]["schedule"] == 14400
        assert beat["acquire-gem-documents"]["task"] == "tenderpilot.acquire_gem_documents"
        assert "sync-gem" not in disabled.conf.beat_schedule
        assert "acquire-gem-documents" not in disabled.conf.beat_schedule
    finally:
        celery.close()
        disabled.close()


async def test_monitor_pause_resume_and_source_restriction(isolated_settings):
    from httpx import ASGITransport, AsyncClient
    from pydantic import SecretStr

    from app.main import create_app

    token = "c" * 64
    cfg = configured(
        isolated_settings,
        app_env="development",
        dev_catalog_enabled=True,
        dev_catalog_token=SecretStr(token),
        storage_backend="s3",
    )
    app = create_app(cfg)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, client=("127.0.0.1", 10000)),
            base_url="http://127.0.0.1/api/v1/development/",
        ) as client,
    ):
        headers = {"Authorization": "Bearer " + token}
        path = "document-acquisition-retry?action="
        assert (await client.get("document-acquisition-metrics")).status_code == 401
        try:
            assert (await client.post(path + "pause", headers=headers)).status_code == 200
            metrics = await client.get("document-acquisition-metrics", headers=headers)
            assert metrics.status_code == 200
            assert metrics.json()["pause_reason"] == "operator_paused"
            assert metrics.json()["daily_request_limit"] == cfg.gem_approved_requests_per_day
            assert (await client.post(path + "resume", headers=headers)).status_code == 200
            async with app.state.sessions.begin() as db:
                (await locked_state(db)).pause_code = "access_restricted"
            assert (await client.post(path + "resume", headers=headers)).status_code == 409
        finally:
            async with app.state.sessions.begin() as db:
                await db.execute(delete(DocumentAcquisitionState))


async def test_retry_after_pauses_every_live_request_path(isolated_settings):
    import httpx

    from app.services.gem_ingestion import GemRunOptions, run_gem

    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)

    async def rejected(_page):
        return httpx.Response(429, headers={"Retry-After": "120"})

    first = None
    try:
        first = await run_gem(cfg, mock_connector(rejected), GemRunOptions())
        assert first.error == "rate_limited"
        second = await run_gem(cfg, mock_connector(rejected), GemRunOptions(dry_run=True))
        assert second.error == "retry_not_before" and second.requests == 0
        with pytest.raises(ProbeError, match="cooldown"):
            await reserve(engine, cfg, document="verified-fixture")
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            progress = GeMProgress.model_validate(state.coordination)
            assert progress.total_requests == 2  # Session initialization and the rejected POST.
            assert state.next_request_at > datetime.now(UTC) + timedelta(seconds=100)
    finally:
        async with AsyncSession(engine) as db, db.begin():
            # The checkpoint also carries Retry-After and blocks later listing tests.
            if first and first.run_id:
                await db.execute(delete(IngestionJob).where(IngestionJob.id == first.run_id))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_listing_timeout_keeps_cursor_for_the_next_run(isolated_settings):
    import httpx
    from sqlalchemy import select

    from app.integrations.tenders.gem_connector import GemConnector

    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)

    def fail(request):
        raise httpx.ConnectTimeout("synthetic", request=request)

    try:
        result = await coordinate(
            cfg,
            connector_factory=lambda: GemConnector(
                transport=httpx.MockTransport(fail), settings=cfg
            ),
        )
        assert result == {
            "status": "failed",
            "error": "connect_timeout",
            "transport_detail": "session GET · connect timeout",
        }
        async with AsyncSession(engine) as db:
            job = await db.scalar(
                select(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                )
            )
            assert job.error_code == "connect_timeout" and job.records_seen == 0
            assert job.connector_checkpoint["transport_detail"] == "session GET · connect timeout"
            assert job.connector_checkpoint["next_page"] == 1
            state = await db.get(DocumentAcquisitionState, "gem")
            assert state.pause_code is None and not state.coordination["last_coordinated"]
            assert state.coordination["daily_requests"] == 1

        async def recovered(page):
            assert page == 1
            return listing(1, [], total=0)

        retry = await coordinate(cfg, connector_factory=lambda: mock_connector(recovered))
        assert retry["status"] == "succeeded"
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(
                delete(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_invalid_rows_are_partial_without_replaying_the_slot(isolated_settings):
    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)
    calls = []

    async def malformed(page):
        calls.append(page)
        return listing(page, [{"b_id": "malformed"}], total=1)

    try:
        result = await coordinate(cfg, connector_factory=lambda: mock_connector(malformed))
        assert result["status"] == "partial"
        assert result["error"] == "invalid_records" and result["invalid_records"] == 1
        assert (await coordinate(cfg, connector_factory=lambda: mock_connector(malformed)))[
            "status"
        ] == "already_coordinated"
        assert calls == [1]
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(
                delete(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_repeated_transient_failures_pause_new_requests_and_alert(isolated_settings, caplog):
    import httpx

    from app.services.gem_ingestion import GemRunOptions, run_gem

    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)
    calls = []
    jobs = []

    async def success(page):
        return listing(page, [], total=0)

    async def offline(page):
        calls.append(page)
        raise httpx.ReadTimeout("private response data")

    try:
        result = await run_gem(cfg, mock_connector(success), GemRunOptions())
        jobs.append(result.run_id)
        assert result.status == "succeeded"
        for attempt, delay in enumerate([0, 30, 60], 1):
            start = datetime.now(UTC)
            report = await run_gem(cfg, mock_connector(offline), GemRunOptions())
            jobs.append(report.run_id)
            assert report.error == "read_timeout"
            assert ("ingestion.repeated_failures source=gem" in caplog.text) == (attempt == 3)
            if delay:
                assert report.retry_not_before >= start + timedelta(seconds=delay)
                retry = await run_gem(cfg, mock_connector(offline), GemRunOptions())
                assert retry.error == "retry_not_before" and retry.requests == 0
                async with AsyncSession(engine) as db, db.begin():
                    (await locked_state(db)).next_request_at = datetime.now(UTC) - timedelta(
                        seconds=1
                    )
        assert calls == [1, 1, 1] and "private response data" not in caplog.text
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(IngestionJob).where(IngestionJob.id.in_(jobs)))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_cooldown_defers_without_calling_source_or_extending_deadline(isolated_settings):
    from app.services.serverless_ingestion import run_cycle

    cfg = configured(isolated_settings, storage_backend="s3", rag_enabled=False)
    engine = create_database_engine(cfg)
    until = datetime.now(UTC) + timedelta(minutes=15)
    try:
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            state.next_request_at = until
        with patch("app.services.gem_coordinator.run_gem") as listing:
            result = await run_cycle(cfg, engine=engine, trigger="admin")
            listing.assert_not_awaited()
        assert result["status"] == "partial"
        assert result["stop_reason"] == "source_cooldown"
        metadata, downloads = result["stages"][:2]
        assert metadata["result"]["status"] == "deferred"
        assert datetime.fromisoformat(metadata["result"]["retry_at"]) == until
        assert downloads["attempts"] == 0 and downloads["blocked"] == "cooldown"
        async with AsyncSession(engine) as db:
            assert (await db.get(DocumentAcquisitionState, "gem")).next_request_at == until
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.parametrize(
    "outcome", ["valid", "missing_csrf", "access_restricted", "rate_limited", "changed", "network"]
)
async def test_resume_gem_holds_pause_during_budgeted_session_check(isolated_settings, outcome):
    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)
    now = datetime.now(UTC)
    calls = []

    async def handle(request):
        calls.append(request.method)
        assert request.url == "https://bidplus.gem.gov.in/all-bids"
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            assert state.pause_code == "missing_csrf"
            assert GeMProgress.model_validate(state.coordination).daily_requests == 1
        with pytest.raises(ProbeError, match="paused"):
            await reserve(engine, cfg, document="ordinary")
        assert (await resume_gem(cfg, transport=transport))["status"] == "lease_conflict"
        if outcome == "changed":
            async with AsyncSession(engine) as db, db.begin():
                (await locked_state(db)).pause_code = "operator_paused"
        if outcome == "access_restricted":
            return httpx.Response(403)
        if outcome == "rate_limited":
            return httpx.Response(429, headers={"Retry-After": "180"})
        if outcome == "network":
            raise httpx.ReadTimeout("private fixture")
        html = (
            "<h1>Missing</h1>"
            if outcome == "missing_csrf"
            else '<input type="hidden" id="csrf_bd_gem_nk" value="private">'
        )
        return httpx.Response(200, headers={"Content-Type": "text/html"}, text=html)

    transport = httpx.MockTransport(handle)
    try:
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            state.pause_code = "missing_csrf"
            state.coordination = {"last_serverless_run": {"status": "partial"}}
        async with AsyncSession(engine) as db:
            assert (await read_status(db, cfg))["health"] == "session_paused"
        result = await resume_gem(cfg, transport=transport)
        assert calls == ["GET"] and "private" not in str(result)
        assert result["status"] == ("resumed" if outcome == "valid" else "still_paused")
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            progress = GeMProgress.model_validate(state.coordination)
            assert not progress.serverless_lease_owner
            assert progress.last_serverless_run == {"status": "partial"}
            assert state.pause_code == {
                "valid": None,
                "changed": "operator_paused",
                "access_restricted": "access_restricted",
            }.get(outcome, "missing_csrf")
            if outcome in {"missing_csrf", "rate_limited", "network"}:
                assert state.next_request_at >= now + timedelta(
                    seconds=180 if outcome == "rate_limited" else 60
                )
        if outcome == "valid":
            assert await resume_gem(cfg, transport=transport) == {"status": "already_active"}
            await reserve(engine, cfg, document="ordinary")
            assert calls == ["GET"]
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_resume_gem_never_bypasses_limits_or_issuer_block(isolated_settings):
    cfg = configured(isolated_settings)
    engine = create_database_engine(cfg)
    now = datetime.now(UTC)
    transport = httpx.MockTransport(lambda _: pytest.fail("unexpected GeM request"))
    try:
        assert (await resume_gem(isolated_settings, transport=transport))["status"] == "disabled"
        async with AsyncSession(engine) as db, db.begin():
            (await locked_state(db)).pause_code = "access_restricted"
        assert (await resume_gem(cfg, transport=transport))["error"] == "source_paused"
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            state.pause_code = "missing_csrf"
            state.next_request_at = now + timedelta(minutes=10)
        assert (await resume_gem(cfg, transport=transport))["error"] == "retry_not_before"
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            state.next_request_at = None
            state.coordination = {"day": now.date().isoformat(), "daily_requests": 50}
        assert (await resume_gem(cfg, transport=transport))["error"] == "daily_request_budget"
        async with AsyncSession(engine) as db, db.begin():
            state = await locked_state(db)
            assert state.pause_code == "missing_csrf"
            assert not GeMProgress.model_validate(state.coordination).serverless_lease_owner
    finally:
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()
