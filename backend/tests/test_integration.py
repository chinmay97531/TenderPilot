import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select, text

from app.core.cache import check_cache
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
            await cache.set(key, "connected", ex=isolated_settings.cache_default_ttl)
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


async def test_import_and_public_catalog(isolated_settings, tmp_path):
    from test_gem_snapshot import SAMPLE_BID, sample_html

    from app.db.models.tender import IngestionJob, TenderRevision
    from app.integrations.tenders.gem import SnapshotFormatError
    from app.services.tender_ingestion import ingest_gem_snapshot

    capture_one = tmp_path / "capture-one.html"
    capture_two = tmp_path / "capture-two.html"
    capture_bad = tmp_path / "capture-bad.html"
    capture_one.write_text(sample_html(), encoding="utf-8")
    capture_two.write_text(sample_html().replace("calibration", "maintenance"), encoding="utf-8")
    capture_bad.write_text("<h1>Server error</h1>", encoding="utf-8")
    os.utime(capture_one, (1_700_000_000, 1_700_000_000))
    os.utime(capture_two, (1_700_000_001, 1_700_000_001))

    first = await ingest_gem_snapshot(isolated_settings, capture_one)
    duplicate = await ingest_gem_snapshot(isolated_settings, capture_one)
    updated = await ingest_gem_snapshot(isolated_settings, capture_two)
    stale = await ingest_gem_snapshot(isolated_settings, capture_one)
    assert [job.changed for job in (first, duplicate, updated, stale)] == [1, 0, 1, 0]
    with pytest.raises(SnapshotFormatError):
        await ingest_gem_snapshot(isolated_settings, capture_bad)

    app = create_app(isolated_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get(
            "/api/v1/tenders",
            params={
                "q": "maintenance",
                "status": "active",
                "source": "gem",
                "closing_from": "2099-12-31",
                "closing_to": "2099-12-31",
                "page_size": 1,
            },
        )
        assert response.status_code == 200, response.text
        catalog = response.json()
        assert catalog["total"] == catalog["page_size"] == 1
        (item,) = catalog["items"]
        assert item["reference_number"] == SAMPLE_BID
        assert item["estimated_value"] is None and item["msme_exemption"] is None

        overview = (await client.get("/api/v1/tenders/overview")).json()
        gem = next(item for item in overview["freshness"] if item["source"] == "gem")
        assert gem["last_success"] and gem["last_attempt"] and gem["status"] == "failed"
        assert gem["active"] <= gem["total"] <= overview["total"]
        # Other tests can have fresher visible notices from the same source.
        assert gem["oldest_observation"] <= gem["latest_observation"]
        assert "error_code" not in gem and "connector_checkpoint" not in gem
        for query, expected in [
            ("imported_from=2000-01-01&sort=imported", 1),
            ("imported_to=2000-01-01", 0),
            ("published_from=2000-01-01", 0),
        ]:
            result = await client.get(f"/api/v1/tenders?q={SAMPLE_BID}&{query}")
            assert result.json()["total"] == expected
        invalid = await client.get(
            "/api/v1/tenders?imported_from=2026-02-01&imported_to=2026-01-01"
        )
        assert invalid.status_code == 422

        detail = await client.get(f"/api/v1/tenders/{item['id']}")
        assert detail.status_code == 200
        assert len(detail.json()["documents"]) == 1
        assert detail.json()["corrigenda"] == []
        assert (await client.get(f"/api/v1/tenders/{uuid4()}")).status_code == 404
        assert (
            await client.get("/api/v1/tenders", params={"min_emd": 10, "max_emd": 5})
        ).status_code == 422
        assert (await client.get("/api/v1/tenders", params={"msme_exemption": True})).json()[
            "total"
        ] == 0
        reference = await client.get("/api/v1/tenders", params={"q": SAMPLE_BID.lower()})
        assert reference.json()["total"] == 1

        async with app.state.sessions() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(TenderRevision)
                .where(TenderRevision.tender_id == UUID(item["id"]))
            )
            assert count == 1
            failed = await session.scalar(
                select(IngestionJob).where(
                    IngestionJob.status == "failed",
                    IngestionJob.error_code == "SnapshotFormatError",
                )
            )
            assert failed is not None
            assert failed.error_code == "SnapshotFormatError"


async def test_freshness_excludes_private_observations_and_partial_jobs(isolated_settings):
    from app.db.models.tender import IngestionJob, Tender, TenderSource
    from app.repositories.tenders import public_freshness

    app = create_app(isolated_settings)
    async with app.router.lifespan_context(app), app.state.sessions() as session:
        key = uuid4().hex
        now = datetime.now(UTC)
        url = "https://example.test/"
        session.add(TenderSource(key=key, name="Test source", homepage=url))
        await session.flush()
        public = Tender(
            source_key=key,
            external_id="visible",
            reference_number="public",
            title="Public",
            official_url=url,
            listing_url=url,
            fingerprint="a" * 64,
            source_observed_at=now - timedelta(days=3),
            last_synced_at=now - timedelta(days=2),
        )
        private = Tender(
            source_key=key,
            external_id="hidden",
            reference_number="private",
            title="Private",
            official_url=url,
            listing_url=url,
            fingerprint="b" * 64,
            source_observed_at=now,
            last_synced_at=now,
            catalog_visible=False,
        )
        session.add_all(
            [
                public,
                private,
                IngestionJob(
                    source_key=key,
                    status="succeeded",
                    records_failed=1,
                    created_at=now - timedelta(hours=4),
                    finished_at=now - timedelta(hours=3),
                ),
            ]
        )

        async def summary():
            await session.flush()
            return next(row for row in await public_freshness(session) if row.source == key)

        row = await summary()
        assert row.total == 1 and row.stale is True
        assert row.latest_observation == public.source_observed_at
        assert row.status == "partial" and row.last_success is None
        assert row.latest_public_sync == public.last_synced_at
        assert not row.attempt_overdue
        running = IngestionJob(
            source_key=key, status="running", created_at=now - timedelta(hours=2)
        )
        session.add(running)
        row = await summary()
        assert row.status == "running" and row.attempt_overdue
        running.created_at = now
        assert not (await summary()).attempt_overdue
        public.source_observed_at = now
        assert (await summary()).stale is False
        public.source_observed_at = now + timedelta(days=1)
        assert (await summary()).stale is True
        assert not row.repeated_failures and row.documented_notices == 0
        assert row.stale_after_hours == 24
        public.source_observed_at = now - timedelta(hours=25)
        assert (await summary()).stale
        for hours in [3, 1]:
            session.add(
                IngestionJob(
                    source_key=key,
                    status="failed",
                    created_at=now - timedelta(hours=hours),
                    finished_at=now - timedelta(minutes=10),
                )
            )
        assert (await summary()).repeated_failures
        running.status = "succeeded"
        running.finished_at = now
        assert not (await summary()).repeated_failures
        from app.db.models.document import DocumentVersion
        from app.db.models.tender import TenderDocument

        for tender in (public, private):
            document = TenderDocument(tender_id=tender.id, title="bid", url=url)
            session.add(document)
            await session.flush()
            for n in (1, 2):
                session.add(
                    DocumentVersion(
                        document_id=document.id,
                        version_number=n,
                        sha256=str(n) * 64,
                        storage_key="test",
                        original_filename="test.pdf",
                        mime_type="application/pdf",
                        size_bytes=42,
                        max_attempts=3,
                        status="completed",
                        finished_at=now,
                    )
                )
        assert (await summary()).documented_notices == 1


async def test_catalog_filters_organizations_without_matching_hidden_buyers(isolated_settings):
    from phase8_fixtures import synthetic

    from app.db.models.tender import Tender
    from app.repositories.tenders import search_tenders
    from app.schemas.tenders import TenderFilters

    app = create_app(isolated_settings)
    async with app.router.lifespan_context(app), app.state.sessions() as session:
        public = await synthetic(session)
        hidden = await synthetic(session)
        for tender_id in (public, hidden):
            tender = await session.get(Tender, tender_id)
            tender.organization = "Water board 21%"
            tender.catalog_visible = tender_id == public
        await session.flush()
        result = await search_tenders(session, TenderFilters(organization="BOARD 21%"))
        assert [item.id for item in result.items] == [public]
        assert not (await search_tenders(session, TenderFilters(organization="board%"))).items
