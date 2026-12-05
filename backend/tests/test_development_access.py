import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.main import create_app

TEST_TOKEN = "a" * 64


def test_development_catalog_disabled_by_default_and_in_production():
    app = create_app(
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SecretStr("postgresql://localhost/tenderpilot"),
            redis_url=SecretStr("redis://localhost/0"),
            cors_origins=["https://frontend.example"],
            auth_signing_key=SecretStr(bytes(range(32)).hex()),
        )
    )
    assert not any("/development/" in path for path in app.openapi()["paths"])
    with pytest.raises(ValidationError, match="APP_ENV=development"):
        Settings(
            _env_file=None,
            app_env="production",
            dev_catalog_enabled=True,
            dev_catalog_token=SecretStr(TEST_TOKEN),
        )
    with pytest.raises(ValidationError, match="32 random bytes"):
        Settings(_env_file=None, dev_catalog_enabled=True, dev_catalog_token=SecretStr("short"))


@pytest.mark.parametrize(
    ("peer", "headers", "expected"),
    [
        ("127.0.0.1", {}, 401),
        ("127.0.0.1", {"Authorization": "Bearer " + "b" * 64}, 401),
        ("127.0.0.1", {"Host": "external.test", "Authorization": "Bearer " + TEST_TOKEN}, 404),
        (
            "192.0.2.1",
            {"X-Forwarded-For": "127.0.0.1", "Authorization": "Bearer " + TEST_TOKEN},
            404,
        ),
    ],
)
async def test_catalog_rejects_unauthorized_requests(peer, headers, expected):
    app = create_app(
        Settings(_env_file=None, dev_catalog_enabled=True, dev_catalog_token=SecretStr(TEST_TOKEN))
    )
    async with (
        AsyncClient(
            transport=ASGITransport(app=app, client=(peer, 12345)), base_url="http://127.0.0.1"
        ) as client,
    ):
        result = await client.get("/api/v1/development/tenders", headers=headers)
        assert result.status_code == expected
        assert result.headers["cache-control"] == "private, no-store"
