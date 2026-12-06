from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.accounts.security import identify
from app.assistant.evidence import EvidenceScope
from app.core.config import Settings
from app.db.session import get_session
from app.main import create_app


@pytest.mark.parametrize("environment", ["development", "production"])
@pytest.mark.parametrize(
    ("enabled", "authorized", "status", "reason"),
    [
        (False, False, 404, "disabled"),
        (True, False, 503, "provider_not_configured"),
        (True, True, 200, None),
    ],
)
async def test_catalog_assistant_availability(
    environment, enabled, authorized, status, reason, monkeypatch
):
    settings = Settings(
        _env_file=None,
        app_env=environment,
        cors_origins=["https://frontend.example.invalid"],
        auth_signing_key=bytes(range(32)).hex(),
        database_url="postgresql://fixture@postgres.invalid/fixture",
        database_ssl_mode="verify-full",
        redis_url="rediss://:fixture@valkey.invalid/0",
        gemini_api_key="fixture",
        assistant_enabled=enabled,
        rag_enabled=enabled,
        assistant_allow_external_private=authorized,
        rag_allow_external_private=authorized,
        rag_allow_external_queries=True,
    )
    app = create_app(settings)
    app.state.sessions = object()
    app.dependency_overrides[identify] = lambda: SimpleNamespace()
    app.dependency_overrides[get_session] = lambda: AsyncMock()
    monkeypatch.setattr(EvidenceScope, "ready", AsyncMock(return_value=False))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://api.example.invalid"
    ) as client:
        response = await client.get("/api/v1/assistant/status")
    assert response.status_code == status
    assert response.headers.get("X-TenderPilot-Assistant-State") == reason
    if status == 200:
        assert response.json() == {"enabled": True, "mode": "gemini", "documents_ready": False}
