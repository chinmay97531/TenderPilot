import asyncio
from contextlib import asynccontextmanager
from os import getenv
from secrets import token_urlsafe
from uuid import uuid4

import httpx
import pdfplumber
import pytest
from fastapi import FastAPI
from pydantic import SecretStr, ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.cache import create_cache
from app.core.config import Settings
from app.db.session import create_database_engine
from app.demo.api import mount_demo
from app.demo.config import DemoSettings
from app.demo.fixture import AMENDMENT_PAGES, NOTICE_PAGES, PACKAGING_TEXT, WAIVER_TEXT, pdf
from app.demo.scope import NOTICE, OWNER_EMAIL, TENDER
from app.demo.seed import VERSION_NOTICE, perform
from app.services.document_storage import WORKSPACE

SECRET = "a" * 64
HOST = "judge.example:8443"


def demo_config() -> Settings:
    return Settings(
        _env_file=None,
        app_env="production",
        auth_signing_key=SecretStr("b" * 64),
        cors_origins=["https://" + HOST],
        rag_enabled=True,
        rag_provider="mock",
        assistant_enabled=True,
        assistant_provider="mock",
    )


def test_demo_config_is_explicit_and_rejects_live_provider(monkeypatch):
    monkeypatch.delenv("DEMO_ENABLED", raising=False)
    monkeypatch.setenv("DEMO_HOST", HOST)
    monkeypatch.setenv("DEMO_API_TOKEN", SECRET)
    assert DemoSettings.from_env() is None
    monkeypatch.setenv("DEMO_ENABLED", "true")
    with pytest.raises(ValueError, match="DEMO_ENABLED"):
        DemoSettings.from_env()
    monkeypatch.setenv("DEMO_ENABLED", "1")
    demo = DemoSettings.from_env()
    assert demo is not None
    demo.validate_app(demo_config())
    with pytest.raises(ValueError, match="mock providers"):
        demo.validate_app(demo_config().model_copy(update={"assistant_provider": "gemini"}))
    with pytest.raises(ValueError, match="production cookies"):
        demo.validate_app(demo_config().model_copy(update={"app_env": "development"}))
    for unsupported in ("https://judge.example", "judge.example/path", "judge.example:443"):
        monkeypatch.setenv("DEMO_HOST", unsupported)
        with pytest.raises(ValidationError):
            DemoSettings.from_env()


def test_fixture_has_deterministic_extractable_pdf():
    from io import BytesIO

    for source, clause in ((NOTICE_PAGES, WAIVER_TEXT), (AMENDMENT_PAGES, PACKAGING_TEXT)):
        payload = pdf(source)
        assert pdf(source) == payload
        with pdfplumber.open(BytesIO(payload)) as evidence:
            assert len(evidence.pages) == len(source)
            assert clause in evidence.pages[-1].extract_text()


async def test_demo_mount_requires_private_identity_and_rejects_foreign_data(monkeypatch):
    checks = 0

    @asynccontextmanager
    async def session():
        yield object()

    async def mixed(_):
        nonlocal checks
        checks += 1
        return False

    monkeypatch.setattr("app.demo.api.isolated", mixed)
    app = FastAPI(openapi_url=None)
    app.state.settings = demo_config()
    app.state.sessions = session
    mount_demo(app, DemoSettings(host=HOST, api_token=SecretStr(SECRET)))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    auth = {"Authorization": f"Bearer {SECRET}"}
    root = "/api/v1/demo"
    async with client:
        identity = {"x-tenderpilot-demo-gateway": SECRET, "Host": HOST}
        assert (await client.get(root + "/overview", headers=identity)).status_code == 404
        assert (
            await client.get(root + f"/tenders/{uuid4()}/documents", headers=auth)
        ).status_code == 404
        for method, forbidden in (
            ("GET", "/api/v1/tenders"),
            ("GET", "/api/v1/development/tenders"),
            ("GET", root + "/ingestion"),
            ("GET", root + "/analysis-metrics"),
            ("GET", root + "/document-metrics"),
            ("POST", root + "/auth/register"),
            ("POST", root + f"/tenders/{TENDER}/eligibility/requirements/extract"),
            ("POST", root + f"/tenders/{TENDER}/eligibility/requirements/review"),
        ):
            assert (await client.request(method, forbidden, headers=auth)).status_code == 404
        assert checks == 0
        response = await client.get(root + "/overview", headers=auth)
        assert response.status_code == 503
        assert response.headers["cache-control"] == "private, no-store"
        assert checks == 1


@pytest.mark.integration
async def test_seed_to_reconciled_owner_report():
    database = getenv("TEST_DEMO_DATABASE_URL")
    redis = getenv("TEST_DEMO_REDIS_URL")
    if not database or not redis:
        pytest.skip("Requires a dedicated, internally seeded Phase 12 demo smoke database")
    url = make_url(database)
    if (
        url.host != "127.0.0.1"
        or url.port not in {18432, 18433}
        or not (url.database or "").startswith("tenderpilot_demo")
        or redis not in {"redis://127.0.0.1:18679/0", "redis://127.0.0.1:18680/0"}
    ):
        pytest.fail("Use only the dedicated local demo smoke services")
    password = token_urlsafe(24)
    settings = demo_config().model_copy(
        update={
            "database_url": SecretStr(database),
            "database_ssl_mode": "disable",
            "redis_url": SecretStr(redis),
            "document_storage_path": WORKSPACE / "local-data" / "judge-demo-smoke",
        }
    )
    await perform(settings, "seed", password)
    await perform(settings, "seed", password)
    engine, cache = create_database_engine(settings), create_cache(settings)
    app = FastAPI(openapi_url=None)
    app.state.settings = settings
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    app.state.cache = cache
    app.state.embedding_slots = asyncio.Semaphore(2)
    app.state.assistant_slots = asyncio.Semaphore(2)
    mount_demo(app, DemoSettings(host=HOST, api_token=SecretStr(SECRET)))
    tender = f"/tenders/{TENDER}"
    headers = {"Authorization": f"Bearer {SECRET}", "Origin": f"https://{HOST}"}
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=f"https://{HOST}/api/v1/demo/",
            headers=headers,
        ) as client:
            found = await client.get("tenders", params={"q": "water pump"})
            assert found.status_code == 200 and found.json()["total"] == 1
            hit = await client.post(
                tender + "/documents/search",
                json={"query": "earnest money deposit", "mode": "hybrid"},
            )
            assert hit.status_code == 200 and any(item["page_start"] == 2 for item in hit.json())
            evidence = await client.get(
                tender + f"/documents/{NOTICE}/{VERSION_NOTICE}/content",
                headers={"Range": "bytes=0-15"},
            )
            assert evidence.status_code == 206 and evidence.content.startswith(b"%PDF-")
            assert (await client.get(tender + "/preparation")).status_code == 401
            login = await client.post(
                "auth/login", json={"email": OWNER_EMAIL, "password": password}
            )
            assert login.status_code == 200
            cookies = login.headers.get_list("set-cookie")
            assert len(cookies) == 2
            assert all("Secure" in c and "HttpOnly" in c and "SameSite=lax" in c for c in cookies)
            assessed = await client.post(tender + "/eligibility")
            assert assessed.status_code == 200
            findings = assessed.json()["snapshot"]["result"]["findings"]
            assert any(item["status"] == "exempted" for item in findings)
            dashboard = (await client.get(tender + "/preparation")).json()
            workspace = dashboard["active"]
            assert workspace and not workspace["stale"]
            reports = tender + "/preparation/" + workspace["id"]
            assert (await client.get(reports + "/report")).status_code == 200
            assert len((await client.get("saved-searches")).json()) == 1
            assert "saved_search" in {
                item["type"] for item in (await client.get("notifications")).json()
            }
            await perform(settings, "advance")
            await perform(settings, "advance")
            assert (await client.get(reports)).json()["stale"]
            current = await client.post(tender + "/eligibility")
            assert current.status_code == 200 and current.json()["review_revision"] == 2
            result = await client.patch(
                reports, json={"operation": "reconcile", "version": workspace["version"]}
            )
            assert result.status_code == 200, result.text
            assert not result.json()["stale"]
            assert any(
                task["requirement_id"] == "reusable-packaging"
                for task in result.json()["plan"]["tasks"]
            )
            report = (await client.get(reports + "/report")).json()["workspace"]
            assert report["revision"] == 2 and not report["stale"]
    finally:
        await cache.aclose()
        await engine.dispose()
