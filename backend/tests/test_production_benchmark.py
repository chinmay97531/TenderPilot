from unittest.mock import AsyncMock, Mock

import pytest

from app.db.session import database_url
from app.modules.benchmark_production import (
    CLUSTER,
    DATABASE,
    ROLE,
    explainable,
    nearest_rank,
    require_disposable,
    settings,
)


def test_benchmark_settings_ignore_application_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://not-used.example.test/application")
    monkeypatch.setenv("DB_USER", "not-used")
    monkeypatch.setenv("REDIS_URL", "rediss://not-used.example.test/0")
    monkeypatch.setenv("GEMINI_API_KEY", "not-used")
    cfg = settings()
    url = database_url(cfg)
    assert (url.host, url.port, url.database, url.username) == ("127.0.0.1", 55432, DATABASE, ROLE)
    assert cfg.redis_url.get_secret_value() == "redis://127.0.0.1:6391/0"
    assert cfg.gemini_api_key is None
    assert cfg.rag_provider == "mock"


@pytest.mark.parametrize(
    ("identity", "results", "message", "calls"),
    [
        ((DATABASE, ROLE, "other-cluster"), [], "dedicated disposable", 0),
        ((DATABASE, ROLE, CLUSTER), [False], "Another benchmark", 1),
        ((DATABASE, ROLE, CLUSTER), [True, True], "tender or user rows already exist", 2),
    ],
)
async def test_refuses_wrong_busy_or_populated_databases(identity, results, message, calls):
    connection = Mock()
    connection.execute = AsyncMock(return_value=Mock(one=lambda: identity))
    connection.scalar = AsyncMock(side_effect=results)
    connection.commit = AsyncMock()
    with pytest.raises(RuntimeError, match=message):
        await require_disposable(connection)
    assert connection.scalar.await_count == calls
    connection.commit.assert_not_awaited()


def test_nearest_rank_and_plan_candidate_selection():
    values = list(reversed(range(1, 31)))
    assert nearest_rank(values, 50) == 15
    assert nearest_rank(values, 95) == 29
    assert explainable("SELECT t.id FROM tenders t")
    assert explainable("WITH versions AS (SELECT 1) SELECT * FROM versions")
    assert not explainable("SELECT * FROM alert_watches FOR UPDATE")
    assert not explainable("SELECT pg_advisory_xact_lock($1)")
    assert not explainable("UPDATE notifications SET read_at = now()")
