"""Serverless ingestion mode: auth, leases, budgets, and Celery coexistence."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from test_integration import isolated_settings as isolated_settings

from app.core.config import Settings
from app.db.models.document import DocumentAcquisitionState
from app.main import create_app
from app.services.gem_budget import GeMProgress, locked_state
from app.services.serverless_ingestion import (
    acquire_lease,
    pause_embeddings,
    read_status,
    release_lease,
    resume_embeddings,
    run_cycle,
    run_embed_cycle,
)
from app.workers.celery_app import create_celery

CRON = "a" * 64


def serverless_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "ingestion_execution_mode": "serverless",
        "cron_secret": SecretStr(CRON),
        "serverless_ingestion_document_limit": 5,
        "serverless_ingestion_time_budget_seconds": 60,
        "fetch_data": False,
        "gem_live_authorized": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_serverless_temp_root_uses_tmp_on_vercel(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings(_env_file=None, serverless_ingestion_temp_dir=None)
    assert settings.serverless_temp_root == Path("/tmp/tenderpilot")


def test_serverless_temp_root_honors_explicit_directory():
    settings = Settings(
        _env_file=None, serverless_ingestion_temp_dir=Path("/var/tmp/tenderpilot-extract")
    )
    assert settings.serverless_temp_root == Path("/var/tmp/tenderpilot-extract")


def test_production_serverless_requires_cron_secret():
    signing = bytes(range(32)).hex()
    with pytest.raises(ValueError, match="CRON_SECRET"):
        Settings(
            _env_file=None,
            app_env="production",
            ingestion_execution_mode="serverless",
            database_url=SecretStr(
                "postgresql+asyncpg://app:x@db.example/tenderpilot?sslmode=verify-full"
            ),
            redis_url=SecretStr(
                "rediss://:secret@cache.example:6379/0"
                "?ssl_cert_reqs=required&ssl_check_hostname=true"
            ),
            cors_origins=["https://frontend.example"],
            auth_signing_key=SecretStr(signing),
        ).validate_process("api")


def test_celery_beat_empty_in_serverless_mode():
    celery = create_celery(serverless_settings(fetch_data=True, gem_live_authorized=True))
    try:
        assert celery.conf.beat_schedule == {}
    finally:
        celery.close()


def test_celery_beat_keeps_dispatch_in_celery_mode():
    celery = create_celery(Settings(_env_file=None, ingestion_execution_mode="celery"))
    try:
        assert "dispatch-alerts" in celery.conf.beat_schedule
    finally:
        celery.close()


@pytest.mark.asyncio
async def test_cron_endpoint_auth_and_lease_conflict_response():
    settings = serverless_settings()
    app = create_app(settings)
    transport = ASGITransport(app=app, client=("127.0.0.1", 50000))
    summary = {
        "status": "ok",
        "trigger": "cron",
        "stop_reason": "completed",
        "stages": [],
        "execution_mode": "serverless",
    }
    with patch(
        "app.api.v1.endpoints.ingestion_ops.run_cycle",
        new=AsyncMock(return_value=summary),
    ) as mocked:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/api/v1/internal/ingestion/run")).status_code == 401
            ok = await client.get(
                "/api/v1/internal/ingestion/run",
                headers={"Authorization": f"Bearer {CRON}"},
            )
            assert ok.status_code == 200
            assert ok.json()["status"] == "ok"
            mocked.assert_awaited_once()
    with patch(
        "app.api.v1.endpoints.ingestion_ops.run_cycle",
        new=AsyncMock(
            return_value={
                "status": "lease_conflict",
                "trigger": "cron",
                "stop_reason": "lease_conflict",
                "stages": [],
                "execution_mode": "serverless",
            }
        ),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            conflict = await client.get(
                "/api/v1/internal/ingestion/run",
                headers={"Authorization": f"Bearer {CRON}"},
            )
            assert conflict.status_code == 409


@pytest.mark.asyncio
async def test_admin_endpoints_require_admin_role():
    from types import SimpleNamespace
    from uuid import uuid4

    from app.accounts import security
    from app.accounts.security import Principal

    settings = serverless_settings(
        auth_signing_key=SecretStr("cd" * 32),
        app_env="development",
    )
    app = create_app(settings)
    user = SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        full_name="User",
        account_type="individual",
        role="user",
    )
    principal = Principal(user=user, session_id=uuid4())  # type: ignore[arg-type]

    async def identify():
        return principal

    app.dependency_overrides[security.identify] = identify
    transport = ASGITransport(app=app, client=("127.0.0.1", 50000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        denied = await client.post(
            "/api/v1/admin/ingestion/run",
            headers={"Origin": "http://localhost:3000"},
        )
        assert denied.status_code == 403
        denied = await client.post(
            "/api/v1/admin/ingestion/resume-gem", headers={"Origin": "http://localhost:3000"}
        )
        assert denied.status_code == 403
        for operation in ("retry", "backfill", "fetch"):
            response = await client.post(
                f"/api/v1/admin/ingestion/documents/{operation}",
                headers={"Origin": "http://localhost:3000"},
            )
            assert response.status_code == 403
    user.role = "admin"
    with patch(
        "app.api.v1.endpoints.ingestion_ops.resume_gem",
        new=AsyncMock(return_value={"status": "resumed"}),
    ) as resume:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            url = "/api/v1/admin/ingestion/resume-gem"
            assert (
                await client.post(url, headers={"Origin": "https://other.example"})
            ).status_code == 403
            resume.assert_not_awaited()
            headers = {"Origin": "http://localhost:3000"}
            result = await client.post(url, headers=headers)
            assert result.status_code == 200 and result.json() == {"status": "resumed"}
            assert "no-store" in result.headers["Cache-Control"]
            resume.return_value = {"status": "lease_conflict"}
            assert (await client.post(url, headers=headers)).status_code == 409

    with patch(
        "app.api.v1.endpoints.ingestion_ops.run_cycle",
        new=AsyncMock(
            return_value={
                "status": "ok",
                "trigger": "admin",
                "stop_reason": "completed",
                "stages": [],
                "execution_mode": "serverless",
            }
        ),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            allowed = await client.post(
                "/api/v1/admin/ingestion/run",
                headers={"Origin": "http://localhost:3000"},
            )
            assert allowed.status_code == 200
            assert allowed.json()["trigger"] == "admin"
            for operation in ("retry", "backfill", "fetch"):
                response = await client.post(
                    f"/api/v1/admin/ingestion/documents/{operation}",
                    headers={"Origin": "http://localhost:3000"},
                )
                assert response.status_code == 200
    with patch(
        "app.api.v1.endpoints.ingestion_ops.run_embed_cycle",
        new=AsyncMock(
            return_value={
                "status": "ok",
                "trigger": "admin",
                "stop_reason": "completed",
                "indexed": 3,
                "extracted": 1,
                "mode": "embed",
                "stages": [{"stage": "index", "documents": 3}],
                "execution_mode": "serverless",
            }
        ),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            embed = await client.post(
                "/api/v1/admin/ingestion/embed",
                headers={"Origin": "http://localhost:3000"},
            )
            assert embed.status_code == 200
            assert embed.json()["mode"] == "embed"
            assert embed.json()["indexed"] == 3
    with patch(
        "app.api.v1.endpoints.ingestion_ops.pause_embeddings",
        new=AsyncMock(return_value={"status": "paused", "embeddings_operator_paused": True}),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            paused = await client.post(
                "/api/v1/admin/ingestion/pause-embeddings",
                headers={"Origin": "http://localhost:3000"},
            )
            assert paused.status_code == 200
            assert paused.json()["embeddings_operator_paused"] is True
    with patch(
        "app.api.v1.endpoints.ingestion_ops.resume_embeddings",
        new=AsyncMock(return_value={"status": "resumed", "embeddings_operator_paused": False}),
    ):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resumed = await client.post(
                "/api/v1/admin/ingestion/resume-embeddings",
                headers={"Origin": "http://localhost:3000"},
            )
            assert resumed.status_code == 200
            assert resumed.json()["embeddings_operator_paused"] is False


def _sessionmaker_stub():
    sessions = MagicMock()
    context = AsyncMock()
    context.__aenter__.return_value = MagicMock()
    context.__aexit__.return_value = None
    sessions.begin = MagicMock(return_value=context)
    return sessions


@pytest.mark.asyncio
async def test_read_status_includes_failure_diagnostics():
    metrics = MagicMock(
        last_coordinated=None,
        last_sync=None,
        next_request=None,
        eligible_remaining=4,
        pending_downloads=3,
        failed_downloads=2,
        pending_embeddings=7,
        quota_paused=True,
        daily_http_requests=50,
        daily_request_limit=50,
        pause_reason=None,
        enabled=True,
        recent_errors={"empty_document": 2, "unverified_reference": 1},
    )
    samples = [
        {
            "reference_number": "GEM/2026/R/1",
            "error_code": "empty_document",
            "url": "https://bidplus.gem.gov.in/showradocumentPdf/1",
        }
    ]
    index_samples = [
        {
            "reference_number": "GEM/2026/B/2",
            "error_code": "embedding_rate_limit",
            "status": "queued",
            "version_id": "00000000-0000-0000-0000-000000000002",
        }
    ]
    session = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.execute.return_value = MagicMock()
    session.execute.return_value.mappings.return_value = [{"status": "failed", "records_failed": 1}]
    with (
        patch(
            "app.repositories.acquisition_metrics.read_acquisition_metrics",
            new=AsyncMock(return_value=metrics),
        ),
        patch(
            "app.services.serverless_ingestion.failed_download_samples",
            new=AsyncMock(return_value=samples),
        ),
        patch(
            "app.services.serverless_ingestion.queue_counts",
            new=AsyncMock(
                return_value={
                    "pending_downloads": 3,
                    "failed_downloads": 2,
                    "pending_extraction": 1,
                    "failed_extraction": 0,
                    "pending_index": 7,
                    "failed_index": 4,
                }
            ),
        ),
        patch(
            "app.services.serverless_ingestion.recent_index_error_counts",
            new=AsyncMock(return_value={"embedding_rate_limit": 4}),
        ),
        patch(
            "app.services.serverless_ingestion.failed_index_samples",
            new=AsyncMock(return_value=index_samples),
        ),
    ):
        payload = await read_status(session, serverless_settings(), cache=None)
    assert payload["budget_exhausted"] is True
    assert payload["listing_history"] == [{"status": "failed", "records_failed": 1}]
    assert payload["recent_errors"] == {"empty_document": 2, "unverified_reference": 1}
    assert payload["failed_samples"] == samples
    assert payload["pending_downloads"] == 3
    assert payload["failed_downloads"] == 2
    assert payload["pending_extraction"] == 1
    assert payload["failed_embeddings"] == 4
    assert payload["recent_index_errors"] == {"embedding_rate_limit": 4}
    assert payload["failed_index_samples"] == index_samples
    assert payload["quota_paused"] is True
    assert payload["embeddings_operator_paused"] is None


@pytest.mark.asyncio
async def test_pause_and_resume_embeddings_toggle_operator_flag():
    key = SecretStr(uuid4().hex)
    settings = serverless_settings(gemini_api_key=key)
    store: dict[str, str] = {}
    cache = AsyncMock()
    cache.set = AsyncMock(side_effect=lambda name, value, ex=None: store.__setitem__(name, value))
    cache.delete = AsyncMock(side_effect=lambda name: 1 if store.pop(name, None) is not None else 0)
    cache.exists = AsyncMock(side_effect=lambda name: name in store)
    cache.aclose = AsyncMock()
    with patch("app.services.serverless_ingestion.create_cache", return_value=cache):
        paused = await pause_embeddings(settings)
        resumed = await resume_embeddings(settings)
    assert paused == {"status": "paused", "embeddings_operator_paused": True}
    assert resumed == {"status": "resumed", "embeddings_operator_paused": False}
    assert cache.set.await_count == 1
    assert cache.delete.await_count == 1


@pytest.mark.asyncio
async def test_run_embed_cycle_short_circuits_when_operator_paused():
    settings = serverless_settings(
        serverless_ingestion_time_budget_seconds=90,
        rag_enabled=True,
        rag_provider="mock",
        gemini_api_key=SecretStr("operator-pause-key"),
    )
    with (
        patch("app.services.serverless_ingestion.create_database_engine") as engine_factory,
        patch(
            "app.services.serverless_ingestion.acquire_lease",
            new=AsyncMock(return_value=GeMProgress()),
        ) as lease,
        patch("app.services.serverless_ingestion.release_lease", new=AsyncMock()) as release,
        patch(
            "app.services.serverless_ingestion.queue_counts",
            new=AsyncMock(
                return_value={
                    "pending_downloads": 0,
                    "failed_downloads": 0,
                    "pending_extraction": 0,
                    "failed_extraction": 0,
                    "pending_index": 9,
                    "failed_index": 0,
                }
            ),
        ),
        patch("app.services.serverless_ingestion.process_one", new=AsyncMock()) as extract,
        patch("app.services.serverless_ingestion.process_index", new=AsyncMock()) as index,
        patch(
            "app.services.serverless_ingestion.embeddings_operator_paused",
            new=AsyncMock(return_value=True),
        ),
        patch("app.services.serverless_ingestion.create_cache") as cache_factory,
        patch(
            "app.services.serverless_ingestion.async_sessionmaker",
            return_value=_sessionmaker_stub(),
        ),
    ):
        cache = AsyncMock()
        cache.aclose = AsyncMock()
        cache_factory.return_value = cache
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        engine_factory.return_value = engine
        result = await run_embed_cycle(settings, trigger="admin")
    assert result["stop_reason"] == "operator_paused"
    assert result["indexed"] == 0
    assert result["embeddings_operator_paused"] is True
    lease.assert_not_awaited()
    release.assert_not_awaited()
    extract.assert_not_awaited()
    index.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_embed_cycle_skips_acquire_and_indexes():
    settings = serverless_settings(
        serverless_ingestion_time_budget_seconds=90,
        rag_enabled=True,
        rag_provider="mock",
    )
    index = AsyncMock(side_effect=[True, True, False])

    async def extract_once(*args, report, **kwargs):
        if report.completed:
            return False
        report.completed += 1
        return True

    extract = AsyncMock(side_effect=extract_once)
    with (
        patch("app.services.serverless_ingestion.create_database_engine") as engine_factory,
        patch(
            "app.services.serverless_ingestion.acquire_lease",
            new=AsyncMock(return_value=GeMProgress()),
        ),
        patch("app.services.serverless_ingestion.release_lease", new=AsyncMock()),
        patch(
            "app.services.serverless_ingestion.queue_counts",
            new=AsyncMock(
                return_value={
                    "pending_downloads": 0,
                    "failed_downloads": 0,
                    "pending_extraction": 0,
                    "failed_extraction": 0,
                    "pending_index": 1,
                    "failed_index": 0,
                }
            ),
        ),
        patch("app.services.serverless_ingestion.coordinate", new=AsyncMock()) as coordinate,
        patch(
            "app.services.serverless_ingestion.run_batch", new=AsyncMock(return_value=1)
        ) as batch,
        patch("app.services.serverless_ingestion.process_one", new=extract),
        patch("app.services.serverless_ingestion.process_index", new=index),
        patch(
            "app.services.serverless_ingestion.gemini_quota_paused",
            new=AsyncMock(return_value=False),
        ),
        patch(
            "app.services.serverless_ingestion.embeddings_operator_paused",
            new=AsyncMock(return_value=False),
        ),
        patch("app.services.serverless_ingestion.create_cache") as cache_factory,
        patch(
            "app.services.serverless_ingestion.async_sessionmaker",
            return_value=_sessionmaker_stub(),
        ),
    ):
        cache = AsyncMock()
        cache.aclose = AsyncMock()
        cache_factory.return_value = cache
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        engine_factory.return_value = engine
        result = await run_embed_cycle(settings, trigger="admin")
    assert result["mode"] == "embed"
    assert result["acquired"] == 0
    assert result["extracted"] == 1
    assert result["indexed"] == 2
    assert result["stop_reason"] == "completed"
    coordinate.assert_not_awaited()
    batch.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_cycle_skips_remote_gem_when_gates_disabled():
    settings = serverless_settings(serverless_ingestion_time_budget_seconds=90)
    with (
        patch("app.services.serverless_ingestion.create_database_engine") as engine_factory,
        patch(
            "app.services.serverless_ingestion.acquire_lease",
            new=AsyncMock(return_value=GeMProgress()),
        ),
        patch("app.services.serverless_ingestion.release_lease", new=AsyncMock()),
        patch("app.services.serverless_ingestion.queue_counts", new=AsyncMock(return_value={})),
        patch("app.services.serverless_ingestion.coordinate", new=AsyncMock()) as coordinate,
        patch(
            "app.services.serverless_ingestion.run_batch", new=AsyncMock(return_value=0)
        ) as batch,
        patch("app.services.serverless_ingestion.process_one", new=AsyncMock(return_value=False)),
        patch("app.services.serverless_ingestion.process_index", new=AsyncMock(return_value=False)),
        patch(
            "app.services.serverless_ingestion.process_analysis", new=AsyncMock(return_value=False)
        ),
        patch("app.alerts.service.dispatch_alerts", new=AsyncMock(return_value={"created": 0})),
        patch("app.accounts.avatars.available", return_value=False),
        patch(
            "app.services.serverless_ingestion.async_sessionmaker",
            return_value=_sessionmaker_stub(),
        ),
    ):
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        engine_factory.return_value = engine
        result = await run_cycle(settings, trigger="cron")
    assert result["status"] == "ok"
    assert any(stage.get("result", {}).get("status") == "disabled" for stage in result["stages"])
    coordinate.assert_not_awaited()
    batch.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_cycle_stops_on_time_budget():
    settings = serverless_settings(
        serverless_ingestion_time_budget_seconds=30,
        fetch_data=True,
        gem_live_authorized=True,
        gem_approved_requests_per_day=10,
        gem_approved_documents_per_batch=10,
        gem_approved_request_delay_seconds=1,
    )

    def remaining_values(_deadline: float) -> float:
        # First coordinate check has enough budget; later stages see exhaustion.
        remaining_values.calls += 1  # type: ignore[attr-defined]
        return 40 if remaining_values.calls == 1 else 5  # type: ignore[attr-defined]

    remaining_values.calls = 0  # type: ignore[attr-defined]

    with (
        patch("app.services.serverless_ingestion.create_database_engine") as engine_factory,
        patch(
            "app.services.serverless_ingestion.acquire_lease",
            new=AsyncMock(return_value=GeMProgress()),
        ),
        patch("app.services.serverless_ingestion.release_lease", new=AsyncMock()),
        patch("app.services.serverless_ingestion.queue_counts", new=AsyncMock(return_value={})),
        patch("app.services.serverless_ingestion.remaining", side_effect=remaining_values),
        patch(
            "app.services.serverless_ingestion.coordinate",
            new=AsyncMock(return_value={"status": "ok"}),
        ),
        patch("app.services.serverless_ingestion.run_batch", new=AsyncMock(return_value=0)),
        patch("app.services.serverless_ingestion.process_one", new=AsyncMock(return_value=False)),
        patch("app.alerts.service.dispatch_alerts", new=AsyncMock(return_value={})),
        patch("app.accounts.avatars.available", return_value=False),
        patch(
            "app.services.serverless_ingestion.async_sessionmaker",
            return_value=_sessionmaker_stub(),
        ),
    ):
        engine = AsyncMock()
        engine.dispose = AsyncMock()
        engine_factory.return_value = engine
        result = await run_cycle(settings, trigger="cron")
    assert result["stop_reason"] == "time_budget"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lease_blocks_duplicate_invocations(isolated_settings):
    from app.db.session import create_database_engine

    cfg = isolated_settings.model_copy(
        update={
            "ingestion_execution_mode": "serverless",
            "cron_secret": SecretStr(CRON),
            "serverless_ingestion_time_budget_seconds": 60,
        }
    )
    engine = create_database_engine(cfg)
    try:
        async with AsyncSession(engine) as session, session.begin():
            held = await acquire_lease(
                session,
                owner="first",
                until=datetime.now(UTC) + timedelta(minutes=5),
            )
            assert held is not None
        async with AsyncSession(engine) as session, session.begin():
            assert (
                await acquire_lease(
                    session,
                    owner="second",
                    until=datetime.now(UTC) + timedelta(minutes=5),
                )
                is None
            )
        async with AsyncSession(engine) as session, session.begin():
            await release_lease(session, owner="first", summary={"status": "ok"})
            progress = GeMProgress.model_validate((await locked_state(session)).coordination)
            assert progress.serverless_lease_owner is None
            assert progress.last_serverless_run == {"status": "ok"}
    finally:
        async with AsyncSession(engine) as session, session.begin():
            await session.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.asyncio
async def test_partial_listing_and_quota_do_not_hide_each_other_or_skip_alerts():
    from app.retrieval.provider import EmbeddingError

    settings = serverless_settings(
        fetch_data=True,
        gem_live_authorized=True,
        gem_approved_requests_per_day=50,
        gem_approved_documents_per_batch=8,
        gem_approved_request_delay_seconds=5,
        rag_enabled=True,
        rag_provider="mock",
    )
    index = AsyncMock(side_effect=[True, EmbeddingError("embedding_rate_limit", retryable=True)])
    with (
        patch(
            "app.services.serverless_ingestion.async_sessionmaker",
            return_value=_sessionmaker_stub(),
        ),
        patch(
            "app.services.serverless_ingestion.acquire_lease",
            new=AsyncMock(return_value=GeMProgress()),
        ),
        patch("app.services.serverless_ingestion.release_lease", new=AsyncMock()) as release,
        patch("app.services.serverless_ingestion.queue_counts", new=AsyncMock(return_value={})),
        patch(
            "app.services.serverless_ingestion.coordinate",
            new=AsyncMock(return_value={"status": "failed", "error": "connect_timeout"}),
        ),
        patch("app.services.serverless_ingestion.process_one", new=AsyncMock(return_value=False)),
        patch("app.services.serverless_ingestion.process_index", new=index),
        patch("app.alerts.service.dispatch_alerts", new=AsyncMock(return_value={})) as alerts,
        patch("app.accounts.avatars.available", return_value=False),
    ):
        result = await run_cycle(settings, engine=MagicMock())
    assert result["status"] == "partial" and result["stop_reason"] == "listing_failed"
    assert result["listing_error"] == "connect_timeout"
    assert result["index_error"] == "embedding_rate_limit" and result["indexed"] == 1
    assert index.await_count == 2
    assert release.await_args.kwargs["summary"] == result
    alerts.assert_awaited_once()
