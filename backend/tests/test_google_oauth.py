import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, PASSWORD, register_and_login, settings

from app.accounts import google
from app.main import create_app

pytestmark = pytest.mark.integration


async def test_google_round_trip_verified_signature_and_collision(isolated_settings, monkeypatch):
    client_type = httpx.AsyncClient
    cfg = settings(
        isolated_settings,
        google_client_id="local-fixture.apps.googleusercontent.com",
        google_client_secret=SecretStr("synthetic-oauth-config"),
    )
    app = create_app(cfg)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())) | {"kid": "local-key"}
    email = f"{uuid4().hex}@example.test"
    sub = uuid4().hex
    nonce = ""
    pkce = ""
    verified = True
    requests = 0

    def provider(request):
        nonlocal requests
        requests += 1
        if request.url == google.TOKEN:
            data = parse_qs(request.content.decode())
            assert google.challenge(data["code_verifier"][0]) == pkce
            assert data["redirect_uri"] == [ORIGIN + google.CALLBACK]
            now = datetime.now(UTC)
            encoded = jwt.encode(
                {
                    "iss": "https://accounts.google.com",
                    "aud": cfg.google_client_id,
                    "sub": sub,
                    "nonce": nonce,
                    "exp": now + timedelta(minutes=3),
                    "iat": now,
                    "email": email,
                    "email_verified": verified,
                },
                key,
                algorithm="RS256",
                headers={"kid": "local-key"},
            )
            return httpx.Response(200, json={"id_token": encoded})
        assert request.url == google.KEYS
        return httpx.Response(200, json={"keys": [jwk]})

    monkeypatch.setattr(
        google.httpx,
        "AsyncClient",
        lambda **_: client_type(transport=httpx.MockTransport(provider)),
    )
    root = API + "/auth/google"
    async with (
        app.router.lifespan_context(app),
        client_type(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as browser,
    ):

        async def start():
            nonlocal nonce, pkce
            started = await browser.get(root + "/start", params={"next": "/assistant"})
            assert started.status_code == 303
            params = parse_qs(urlsplit(started.headers["location"]).query)
            nonce, pkce = params["nonce"][0], params["code_challenge"][0]
            # Exercise the backend directly at its internal route instead of through the BFF.
            return params["state"][0]

        async def callback(state):
            return await browser.get(
                root + "/callback",
                params={"state": state, "code": "simulated-code"},
                headers={
                    "Cookie": f"tp_google_state={state}"
                    + (
                        f"; tp_access={access}"
                        if (access := browser.cookies.get("tp_access"))
                        else ""
                    )
                },
            )

        state = await start()
        assert (await callback("a" * 43)).headers["location"].startswith("/account/login")
        assert requests == 0
        accepted = await callback(state)
        assert accepted.headers["location"] == "/assistant"
        me = await browser.get(API + "/auth/me")
        assert me.json()["email"] == email and me.json()["verified_at"]
        assert requests == 2
        assert (await callback(state)).headers["location"].startswith("/account/login")
        assert requests == 2

        browser.cookies.clear()
        email = f"{uuid4().hex}@example.test"
        sub = uuid4().hex
        browser.headers["Origin"] = ORIGIN
        await register_and_login(browser, email)
        browser.cookies.clear()
        assert (await callback(await start())).headers["location"].startswith("/account/login")
        assert (await browser.get(API + "/auth/me")).status_code == 401

        await register_and_login(browser, email)
        wrong = await browser.post(root + "/link", json={"current_password": "incorrect"})
        assert wrong.status_code == 403
        linking = await browser.post(root + "/link", json={"current_password": PASSWORD})
        assert linking.status_code == 200
        linked = parse_qs(urlsplit(linking.json()["authorization_url"]).query)
        nonce, pkce = linked["nonce"][0], linked["code_challenge"][0]
        assert (await callback(linked["state"][0])).headers["location"] == "/account/settings"
        assert (await browser.get(API + "/auth/me")).json()["google_linked"]
        browser.cookies.clear()
        assert (await callback(await start())).headers["location"] == "/assistant"
        browser.cookies.clear()

        email = f"{uuid4().hex}@example.test"
        sub = uuid4().hex
        verified = False
        assert (await callback(await start())).headers["location"].startswith("/account/login")
        assert (await browser.get(API + "/auth/me")).status_code == 401
