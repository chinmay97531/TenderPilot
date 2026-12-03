import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text

from app.core.cache import cache_set, check_cache
from app.core.config import Settings
from app.db.session import check_database, database_url
from app.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
def isolated_settings() -> Settings:
    db = os.getenv("TEST_DATABASE_URL")
    redis = os.getenv("TEST_REDIS_URL")
    if not db or not redis:
        pytest.skip("Run make test-integration for isolated Docker services")

    settings = Settings(
        _env_file=None,
        app_env="testing",
        database_url=SecretStr(db),
        database_ssl_mode="disable",
        db_user=None,
        db_password=None,
        redis_url=SecretStr(redis),
        cache_default_ttl=30,
    )
    if database_url(settings).database != "tenderpilot_test":
        pytest.fail("Integration tests require the tenderpilot_test database")
    return settings


async def test_database_and_pgvector(isolated_settings):
    app = create_app(isolated_settings)
    async with app.router.lifespan_context(app):
        await check_database(app.state.engine)
        async with app.state.sessions() as session:
            result = await session.scalar(text("SELECT '[1,2]'::vector <-> '[4,6]'::vector"))
            assert result == 5
            assert await session.scalar(text("SHOW TIME ZONE")) == "UTC"


async def test_valkey_round_trip_and_ttl(isolated_settings):
    app = create_app(isolated_settings)
    async with app.router.lifespan_context(app):
        cache = app.state.cache
        await check_cache(cache)
        key = f"tenderpilot:test:{uuid4()}"
        try:
            await cache_set(cache, isolated_settings, key, "connected")
            assert await cache.get(key) == "connected"
            assert 0 < await cache.ttl(key) <= isolated_settings.cache_default_ttl
        finally:
            await cache.delete(key)


async def test_live_readiness(isolated_settings):
    app = create_app(isolated_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/api/v1/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
