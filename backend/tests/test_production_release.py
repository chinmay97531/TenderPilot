from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from test_config import production_settings
from test_integration import isolated_settings as isolated_settings

from app.accounts.schemas import Register
from app.main import create_app
from app.modules.provision_account import provision


@pytest.mark.parametrize(
    ("route", "body", "status"),
    [
        (
            "register",
            {"email": "new@example.test", "password": "fixture-password-123", "full_name": "New"},
            403,
        ),
        ("forgot-password", {"email": "new@example.test"}, 503),
        ("resend-verification", {"email": "new@example.test"}, 503),
    ],
)
async def test_production_does_not_promise_unsupported_account_delivery(route, body, status):
    app = create_app(production_settings())
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="https://api.example") as client,
    ):
        response = await client.post(
            "/api/v1/auth/" + route, json=body, headers={"Origin": "https://frontend.example"}
        )
    assert response.status_code == status
    assert response.headers["cache-control"] == "private, no-store"
    assert "new@example.test" not in response.text


@pytest.mark.integration
async def test_provisioned_account_secure_cookie_and_csrf(isolated_settings):
    settings = production_settings(
        database_url=isolated_settings.database_url,
        database_ssl_mode="disable",
        redis_url=isolated_settings.redis_url,
    )
    body = Register.model_validate(
        {
            "email": f"{uuid4().hex}@example.test",
            "password": "fixture-password-123",
            "full_name": "Demo",
        }
    )
    assert await provision(settings, body)
    assert not await provision(
        settings, body.model_copy(update={"full_name": "Should not replace the first account"})
    )
    app = create_app(settings)
    origin = settings.cors_origins[0]
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=origin) as client,
    ):
        credentials = {"email": body.email, "password": body.password.get_secret_value()}
        rejected = await client.post(
            "/api/v1/auth/login", json=credentials, headers={"Origin": "http://frontend.example"}
        )
        assert rejected.status_code == 403
        response = await client.post(
            "/api/v1/auth/login", json=credentials, headers={"Origin": origin}
        )
        assert response.status_code == 200
        assert response.json()["full_name"] == "Demo"
        assert response.json()["role"] == "user"
        cookies = response.headers.get_list("set-cookie")
        assert len(cookies) == 2
        assert all(
            "Secure" in cookie
            and "HttpOnly" in cookie
            and "SameSite=lax" in cookie
            and "Domain=" not in cookie
            for cookie in cookies
        )
        assert (await client.get("/api/v1/auth/me")).status_code == 200
        logout = await client.post("/api/v1/auth/logout", headers={"Origin": origin})
        assert logout.status_code == 200
        assert all("Max-Age=0" in cookie for cookie in logout.headers.get_list("set-cookie"))
        assert (await client.get("/api/v1/auth/me")).status_code == 401
