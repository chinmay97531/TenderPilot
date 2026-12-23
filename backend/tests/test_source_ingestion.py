import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, quote

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from test_integration import isolated_settings as isolated_settings

from app.db.models.tender import IngestionJob, Tender, TenderDocument, TenderRevision
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, GemConnector, normalize_gem, parse_listing
from app.integrations.tenders.gem_http import COOKIE, FORM_FIELD, ProbeError
from app.integrations.tenders.source import ObservedPage, SourcePage, TenderSourceConnector
from app.repositories.tenders import get_tender
from app.services import source_ingestion
from app.services.source_ingestion import content_hash, ingest, ingest_connector, ingest_gem_json
from app.services.tender_ingestion import ingest_gem_snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "gem-listing-synthetic.json"


def record(number: int = 910010) -> dict[str, object]:
    return {"b_id": number, "b_bid_number": f"GEM/2099/B/{number}"}


def envelope(docs: list[object], *, offset: int = 0, total: int = 11) -> dict[str, object]:
    return {
        "response": {
            "response": {
                "numFound": total,
                "start": offset,
                "numFoundExact": True,
                "docs": docs,
            }
        }
    }


def test_normalization_and_hash_preserve_uncertain_dates_and_identity() -> None:
    page = parse_listing(json.loads(FIXTURE.read_bytes()))
    assert page.total == 6 and page.next_page is None
    tender, auction, sparse = map(normalize_gem, page.records[:3])
    assert tender.model_dump(mode="json")["starts_at"] == "2099-03-01T04:30:00Z"
    assert tender.quantity == 3 and tender.ministry == "Synthetic Ministry"
    assert tender.category == "Calibration, Equipment maintenance"
    assert tender.corrigendum is True and tender.representation is False
    assert tender.document_url == f"https://bidplus.gem.gov.in/showbidDocument/{tender.external_id}"
    assert (
        auction.tender_type == "reverse_auction"
        and auction.parent_reference == tender.reference_number
    )
    assert (
        auction.document_url
        == f"https://bidplus.gem.gov.in/showradocumentPdf/{auction.external_id}"
    )
    assert (
        auction.closes_at is None
        and auction.raw_metadata["final_end_date"] == "2099-03-15 11:00:00"
    )
    assert auction.status == "unknown" and auction.raw_metadata["b_status"] == 42
    assert sparse.title is sparse.estimated_value is sparse.organization is None
    original = record()
    equivalent = dict(reversed(list(original.items())))
    equivalent["session_cookie"] = "synthetic-secret"
    assert content_hash(normalize_gem(original)) == content_hash(normalize_gem(equivalent))
    assert content_hash(normalize_gem(original)) != content_hash(
        normalize_gem({**original, "b_title": "changed"})
    )


@pytest.mark.parametrize("invalid", [None, {}, {"b_id": [1, 2], "b_bid_number": "GEM/2099/B/1"}])
def test_invalid_records(invalid: object) -> None:
    with pytest.raises(ProbeError):
        normalize_gem(invalid)


async def test_connector_disabled_without_explicit_authorization() -> None:
    connector = GemConnector()
    with pytest.raises(ProbeError) as error:
        async with connector:
            pytest.fail("The default connector must not open a network session")
    assert error.value.code == "access_disabled"


async def test_connector_honors_protocol_rotation_pagination_and_documents() -> None:
    posts = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal posts
        if request.url.path == "/all-bids":
            return httpx.Response(
                200,
                text="<h1>Mock</h1>",
                headers={
                    "Content-Type": "text/html",
                    "Set-Cookie": f"{COOKIE}=initial; Path=/; Secure",
                },
            )
        if request.url.path == "/showbidDocument/910010":
            assert "cookie" not in request.headers
            return httpx.Response(
                200,
                content=b"%PDF-1.7\n%%EOF",
                headers={
                    "Content-Type": "application/pdf",
                },
            )
        form = parse_qs(request.content.decode())
        if request.url.path == "/public-bid-other-details/910010":
            assert form[FORM_FIELD] == ["rotated"]
            return httpx.Response(
                200,
                json={
                    "status": 1,
                    "code": 200,
                    "response": {"corrigendum": True, "representation": False},
                },
            )
        payload = json.loads(form["payload"][0])
        assert payload["filter"]["sort"] == "Bid-Start-Date-Latest"
        posts += 1
        if posts == 1:
            assert "page" not in payload
            assert form[FORM_FIELD] == ["initial"]
            return httpx.Response(
                200,
                json=envelope([record(i) for i in range(910010, 910020)]),
                headers={"Set-Cookie": f"{COOKIE}=rotated; Path=/; Secure"},
            )
        assert payload["page"] == 2 and form[FORM_FIELD] == ["rotated"]
        return httpx.Response(200, json=envelope([record(910020)], offset=10))

    connector: TenderSourceConnector = GemConnector(transport=httpx.MockTransport(respond))
    assert connector.capabilities.documents and not connector.capabilities.detail
    async with connector:
        first = await connector.fetch_page(1)
        assert first.next_page == 2 and len(first.records) == 10
        assert (await connector.fetch_page(2)).next_page is None
        assert (await connector.check_corrigenda("910010")).corrigendum
        assert (await connector.fetch_document("910010")).startswith(b"%PDF")
        with pytest.raises(NotImplementedError):
            await connector.fetch_detail("910010")
    with pytest.raises(RuntimeError, match="Initialize"):
        await connector.fetch_page(1)


async def test_connector_rate_limit_is_structured_and_does_not_retry() -> None:
    requests = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        if request.method == "GET":
            return httpx.Response(
                200,
                text="",
                headers={
                    "Content-Type": "text/html",
                    "Set-Cookie": f"{COOKIE}=initial; Path=/; Secure",
                },
            )
        return httpx.Response(429, headers={"Retry-After": "30"})

    async with GemConnector(transport=httpx.MockTransport(respond)) as connector:
        with pytest.raises(ProbeError) as error:
            await connector.fetch_page(1)
    assert (error.value.code, error.value.status, error.value.retry_after) == (
        "rate_limited",
        429,
        30,
    )
    assert requests == 2


@pytest.mark.integration
async def test_fixture_replay_update_and_public_access(isolated_settings, tmp_path: Path) -> None:
    capture = tmp_path / "synthetic.json"
    original = FIXTURE.read_bytes()
    capture.write_bytes(original)
    os.utime(capture, (1_800_000_000, 1_800_000_000))
    first = await ingest_gem_json(isolated_settings, capture)
    assert (
        first.pages,
        first.fetched,
        first.inserted,
        first.updated,
        first.skipped,
        first.failed,
    ) == (1, 6, 3, 0, 1, 2)
    duplicate = await ingest_gem_json(isolated_settings, capture)
    assert (duplicate.inserted, duplicate.updated, duplicate.skipped, duplicate.failed) == (
        0,
        0,
        4,
        2,
    )
    capture.write_bytes(original.replace(b"calibration services", b"maintenance services"))
    os.utime(capture, (1_800_000_001, 1_800_000_001))
    updated = await ingest_gem_json(isolated_settings, capture)
    assert (updated.inserted, updated.updated, updated.skipped, updated.failed) == (0, 1, 3, 2)
    capture.write_bytes(original)
    os.utime(capture, (1_800_000_000, 1_800_000_000))
    stale = await ingest_gem_json(isolated_settings, capture)
    assert stale.updated == 0

    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = create_database_engine(isolated_settings)
    try:
        async with async_sessionmaker(engine)() as session:
            bids = (
                await session.scalars(
                    select(Tender).where(
                        Tender.provider_external_id.in_(["910001", "910002", "910003"])
                    )
                )
            ).all()
            assert len(bids) == 3
            bid = next(item for item in bids if item.external_id == "910001")
            assert "maintenance" in bid.title and await get_tender(session, bid.id) is None
            doc = await session.scalar(
                select(TenderDocument).where(TenderDocument.tender_id == bid.id)
            )
            assert doc is not None and doc.processing_status == "unverified"
            revision = await session.scalar(
                select(TenderRevision).where(TenderRevision.tender_id == bid.id)
            )
            assert revision is not None and revision.fingerprint == bid.connector_fingerprint
            job = await session.get(IngestionJob, updated.job_id)
            assert (
                job is not None
                and job.status == "succeeded"
                and job.error_code == "invalid_records"
            )
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_failed_page_rolls_back_and_first_page_remains(
    isolated_settings, monkeypatch
) -> None:
    write_record = source_ingestion.upsert_record

    async def interrupted(session, info, tender, observed, synced, settings, checkpoint=None):
        result = await write_record(session, info, tender, observed, synced, settings, checkpoint)
        if tender.external_id == "910052":
            await session.execute(text("SELECT 1 / 0"))
        return result

    monkeypatch.setattr(source_ingestion, "upsert_record", interrupted)

    async def pages():
        stamp = datetime(2099, 1, 1, tzinfo=UTC)
        yield ObservedPage(SourcePage([record(910050)], 0, 3, True, 2), stamp)
        yield ObservedPage(SourcePage([record(910051), record(910052)], 10, 3, True, None), stamp)

    result = await ingest(isolated_settings, GEM, pages(), normalize_gem)
    assert result.status == "failed" and result.pages == result.fetched == result.inserted == 1
    assert result.error == DBAPIError.__name__
    engine = create_database_engine(isolated_settings)
    try:
        async with engine.connect() as conn:
            ids = await conn.scalars(
                select(Tender.external_id).where(
                    Tender.external_id.in_(["910050", "910051", "910052"])
                )
            )
            assert ids.all() == ["910050"]
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_connector_import_stops_at_configured_page_limit(isolated_settings) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200,
                text="",
                headers={
                    "Content-Type": "text/html",
                    "Set-Cookie": f"{COOKIE}=initial; Path=/; Secure",
                },
            )
        assert "page" not in json.loads(parse_qs(request.content.decode())["payload"][0])
        return httpx.Response(200, json=envelope([record(i) for i in range(910080, 910090)]))

    result = await ingest_connector(
        isolated_settings, GemConnector(transport=httpx.MockTransport(respond)), max_pages=1
    )
    assert result.pages == 1 and result.inserted == 10


@pytest.mark.integration
async def test_snapshot_can_publish_existing_json_identity(
    isolated_settings, tmp_path: Path
) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from test_gem_snapshot import SAMPLE_BID, sample_html

    bid = "GEM/2099/B/910070"
    capture = tmp_path / "private.json"
    snapshot = tmp_path / "public.html"
    capture.write_text(
        json.dumps(
            envelope(
                [
                    {
                        "b_id": 910070,
                        "b_bid_number": bid,
                        "b_title": "Private title",
                        "estimated_value": "10",
                    }
                ],
                total=1,
            )
        )
    )
    snapshot.write_text(
        sample_html()
        .replace(SAMPLE_BID, bid)
        .replace(quote(SAMPLE_BID, safe=""), quote(bid, safe=""))
    )
    first, second = await asyncio.gather(
        ingest_gem_json(isolated_settings, capture),
        ingest_gem_json(isolated_settings, capture),
    )
    assert first.inserted + second.inserted == 1
    assert (await ingest_gem_snapshot(isolated_settings, snapshot)).changed == 1
    engine = create_database_engine(isolated_settings)
    try:
        async with async_sessionmaker(engine)() as session:
            row = (
                await session.scalars(select(Tender).where(Tender.reference_number == bid))
            ).one()
            public = await get_tender(session, row.id)
            assert public is not None
            assert public.title != "Private title" and public.estimated_value is None
            assert public.external_id == bid and row.provider_external_id == "910070"
            assert len(public.documents) == 1
            assert public.documents[0].url.startswith("https://nicsi.nic.in/")
    finally:
        await engine.dispose()
