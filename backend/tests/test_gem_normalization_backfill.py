import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.db.models.tender import Tender, TenderDocument, TenderRevision
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import normalize_gem, parse_listing
from app.integrations.tenders.gem_http import ProbeError
from app.main import create_app
from app.repositories.tenders import get_tender
from app.services.gem_backfill import audit_gem_backfill
from app.services.source_ingestion import ingest_gem_json

FIXTURE = Path(__file__).parent / "fixtures" / "gem-normalization-sanitized.json"


def test_observed_auction_structure_preserves_dates_status_and_parent() -> None:
    first = parse_listing(json.loads(FIXTURE.read_bytes())).records[0]
    tender = normalize_gem(first)
    assert tender.external_id == "81001001" and tender.tender_type == "reverse_auction"
    assert (tender.starts_at, tender.closes_at) == (
        datetime(2099, 3, 1, 4, 30, tzinfo=UTC),
        datetime(2099, 3, 10, 7, tzinfo=UTC),
    )
    assert tender.published_on == date(2099, 3, 1)
    assert tender.raw_metadata["final_start_date_sort"] == ["2099-03-01T04:30:00Z"]
    assert tender.raw_metadata["b_status"] == [1] and tender.status == "unknown"
    assert tender.raw_metadata["b_id_parent"] == [81001003]
    assert tender.parent_reference == "GEM/2099/B/81001003"
    assert tender.ministry == "Synthetic Ministry" and tender.department == "Synthetic Department"
    assert tender.category == "Synthetic equipment" and tender.quantity == 3


def test_date_aliases_and_identifier_conflict_are_handled_conservatively() -> None:
    row = {
        "id": "81001001",
        "b_bid_number": ["GEM/2099/R/81001001"],
        "final_start_date_sort": ["broken"],
        "final_start_date": [""],
        "b_start_date": ["2099-01-02T08:00:00+05:30"],
        "final_end_date_sort": [],
        "final_end_date": ["2099-02-01T18:00:00"],
        "b_id_parent": [81001001],
        "b_bid_number_parent": ["GEM/2099/B/81001003"],
        "ba_official_details_deptName": ["NA"],
        "b_department_name": ["Synthetic fallback department"],
        "bd_category_name": ["Synthetic fallback category"],
    }
    tender = normalize_gem(row)
    assert tender.external_id == "81001001"
    assert tender.starts_at == datetime(2099, 1, 2, 2, 30, tzinfo=UTC)
    assert tender.closes_at is None
    assert tender.raw_metadata["final_end_date"] == ["2099-02-01T18:00:00"]
    assert tender.parent_reference is None
    assert tender.department == "Synthetic fallback department"
    assert tender.category == "Synthetic fallback category"
    with pytest.raises(ProbeError, match="Conflicting GeM"):
        normalize_gem({**row, "b_id": [81001002]})


@pytest.mark.integration
async def test_backfill_preserves_visibility_and_raw_metadata(isolated_settings) -> None:
    baseline = await audit_gem_backfill(isolated_settings)
    result = await ingest_gem_json(isolated_settings, FIXTURE)
    assert result.inserted == 3
    engine = create_database_engine(isolated_settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    selected = select(Tender).where(
        Tender.provider_external_id.in_(
            (
                "81001001",
                "81001002",
                "81001003",
            )
        )
    )
    try:
        async with sessions.begin() as session:
            records = {row.external_id: row for row in await session.scalars(selected)}
            private = records["81001001"]
            bad_parent = records["81001002"]
            visible = records["81001003"]
            for row in records.values():
                row.starts_at = row.closes_at = row.published_on = None
                row.ministry = row.department = row.parent_reference = None
                row.connector_fingerprint = row.fingerprint = "0" * 64
            visible.catalog_visible = True
            public_id, private_id, wrong_id = visible.id, private.id, bad_parent.id
            private_observation = private.connector_observed_at
            raw = private.raw_metadata.copy()

        preview = await audit_gem_backfill(isolated_settings)
        assert not preview.applied and preview.changed == 2
        assert preview.before["starts_at"] == baseline.before["starts_at"]
        assert preview.after["starts_at"] == baseline.after["starts_at"] + 2
        assert preview.after["department"] == baseline.after["department"] + 1
        assert preview.after["parent_reference"] == baseline.after["parent_reference"] + 1
        assert preview.parents["resolved"] == baseline.parents["resolved"] + 1
        assert (
            preview.parents["id_reference_conflict"]
            == baseline.parents["id_reference_conflict"] + 1
        )
        assert (
            preview.source_fields["ba_official_details_deptName"].missing
            == baseline.source_fields["ba_official_details_deptName"].missing + 1
        )
        async with sessions() as session:
            row = await session.get(Tender, private_id)
            assert row is not None and row.starts_at is None

        caught_up = await audit_gem_backfill(isolated_settings, apply=True)
        assert caught_up.changed == 2 and caught_up.visible_rows_excluded == 1
        replay = await audit_gem_backfill(isolated_settings, apply=True)
        assert replay.changed == 0 and replay.after == caught_up.after
        async with sessions() as session:
            row = await session.get(Tender, private_id)
            assert row is not None and row.raw_metadata == raw
            assert row.connector_observed_at == private_observation
            assert row.starts_at == datetime(2099, 3, 1, 4, 30, tzinfo=UTC)
            assert row.parent_reference == "GEM/2099/B/81001003"
            assert row.catalog_visible is False and await get_tender(session, private_id) is None
            wrong = await session.get(Tender, wrong_id)
            assert wrong is not None and wrong.parent_reference is None
            public = await get_tender(session, public_id)
            assert public is not None and public.published_on is None
            assert (
                await session.scalars(
                    select(TenderDocument.processing_status).where(
                        TenderDocument.tender_id == private_id
                    )
                )
            ).one() == "unverified"
            assert (
                await session.scalars(
                    select(TenderRevision).where(TenderRevision.tender_id == private_id)
                )
            ).one().previous_fingerprint == "0" * 64

        token = "a" * 64
        settings = isolated_settings.model_copy(
            update={
                "app_env": "development",
                "dev_catalog_enabled": True,
                "dev_catalog_token": SecretStr(token),
            }
        )
        app = create_app(settings)
        prefix = "/api/v1"
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client,
        ):
            public_detail = (await client.get(f"{prefix}/tenders/{public_id}")).json()
            assert public_detail["quantity"] is None
            assert public_detail["ministry"] is None
            assert (await client.get(f"{prefix}/tenders/{private_id}")).status_code == 404
            headers = {"Authorization": "Bearer " + token}
            private_detail = await client.get(
                f"{prefix}/development/tenders/{private_id}", headers=headers
            )
            assert private_detail.status_code == 200
            assert private_detail.headers["Cache-Control"] == "private, no-store"
            detail = private_detail.json()
            assert detail["quantity"] == "3.000" and detail["ministry"] == "Synthetic Ministry"
            assert detail["published_on"] is None and detail["starts_on"] == "2099-03-01"
            assert detail["documents"] == [] and "raw_metadata" not in detail
            filtered = await client.get(
                f"{prefix}/development/tenders",
                headers=headers,
                params={"reference": "GEM/2099/R/81001001", "tender_type": "reverse_auction"},
            )
            assert filtered.json()["total"] == 1
            development = await client.get(f"{prefix}/development/overview", headers=headers)
            public = await client.get(f"{prefix}/tenders/overview")
            assert development.json()["total"] > public.json()["total"]
            assert public.json()["ministries"] == []
            assert "Synthetic Ministry" in [r["label"] for r in development.json()["ministries"]]
            for body in (development.json(), public.json()):
                for field in ("departments", "categories", "ministries", "sources"):
                    entries = body[field]
                    assert len(entries) <= 10
                    assert all(row["label"] is not None and row["count"] > 0 for row in entries)
                    assert entries == sorted(entries, key=lambda r: -r["count"])
                assert sum(row["count"] for row in body["sources"]) == body["total"]
            monitoring = await client.get(f"{prefix}/development/ingestion", headers=headers)
            assert monitoring.status_code == 200 and monitoring.json()["total"] >= 1
    finally:
        await engine.dispose()
