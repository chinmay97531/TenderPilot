import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.endpoints import health
from app.main import create_app


async def test_liveness_and_openapi_with_request_id(settings):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get(
            "/api/v1/health",
            headers={"X-Request-ID": "operational-check", "Origin": "http://localhost:3000"},
        )
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["x-request-id"] == "operational-check"
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert response.headers["access-control-expose-headers"] == "X-Request-ID"

        preflight = await client.options(
            "/api/v1/ready",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Request-ID",
            },
        )
        assert preflight.status_code == 200
        assert (await client.get("/docs")).status_code == 200
        contract = (await client.get("/openapi.json")).json()
        assert "503" in contract["paths"]["/api/v1/ready"]["get"]["responses"]


@pytest.mark.parametrize(
    ("failure", "status_code", "status"),
    [
        (None, 200, "ready"),
        ("database", 503, "not_ready"),
        ("cache", 503, "not_ready"),
        ("timeout", 503, "not_ready"),
    ],
)
async def test_readiness(settings, monkeypatch, failure, status_code, status):
    async def database(_engine):
        if failure == "database":
            raise ConnectionError("example-internal-detail")
        if failure == "timeout":
            await asyncio.sleep(5)

    async def cache(_cache):
        if failure == "cache":
            raise ConnectionError("example-internal-detail")

    monkeypatch.setattr(health, "check_database", database)
    monkeypatch.setattr(health, "check_cache", cache)
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/api/v1/ready")
        assert response.status_code == status_code
        assert response.json() == {"status": status}
        assert response.headers["cache-control"] == "no-store"


async def test_global_errors_are_sanitized(settings):
    app = create_app(settings)

    @app.get("/test-exception")
    async def raise_error():
        raise ValueError("example-internal-detail")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(
            "/test-exception", headers={"Origin": "http://localhost:3000", "X-Request-ID": "bad id"}
        )
        request_id = response.headers["x-request-id"]
        assert response.status_code == 500
        assert request_id != "bad id"
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert response.json() == {
            "error": {"message": "Internal Server Error", "request_id": request_id}
        }
        missing = await client.get("/missing")
        assert missing.json()["error"]["message"] == "Not Found"
