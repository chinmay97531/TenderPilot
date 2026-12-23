import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.db.models.document import DocumentAcquisitionState
from app.db.models.tender import IngestionJob, Tender
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GemConnector, normalize_gem
from app.integrations.tenders.gem_http import COOKIE, FORM_FIELD
from app.modules import ingest_gem
from app.repositories.tenders import get_tender
from app.services import source_ingestion
from app.services.gem_ingestion import GemRunOptions, run_gem
from scripts import test_gem_connection as probe


@pytest.fixture
def gem_settings(isolated_settings):
    return isolated_settings.model_copy(update={"fetch_data": True, "gem_live_authorized": True})


async def test_disabled_flag_stops_before_opening_database_or_connector():
    from app.core.config import Settings

    def never_requested(_):
        pytest.fail("Disabled ingestion attempted a source request")

    report = await run_gem(
        Settings(_env_file=None), mock_connector(never_requested), GemRunOptions()
    )
    assert report.error == "fetch_disabled"
    assert report.requests == report.pages_fetched == 0


def record(number: int, *, auction: bool = False, **data: object) -> dict[str, object]:
    kind = "R" if auction else "B"
    return {"b_id": number, "b_bid_number": f"GEM/2099/{kind}/{number}", **data}


def listing(page: int, rows: list[object], *, total: int = 20) -> httpx.Response:
    body = {
        "response": {
            "response": {
                "numFound": total,
                "numFoundExact": True,
                "start": (page - 1) * 10,
                "docs": rows,
            }
        },
    }
    return httpx.Response(200, json=body, headers={"Content-Type": "text/html; charset=utf-8"})


def mock_connector(
    api: Callable[[int], Awaitable[httpx.Response]], *, delay: float = 0
) -> GemConnector:
    async def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.url.path == "/all-bids"
            return httpx.Response(
                200,
                text="<html></html>",
                headers={
                    "Content-Type": "text/html",
                    "Set-Cookie": f"{COOKIE}=fixture-only; Path=/; Secure; Max-Age=1200",
                },
            )
        assert request.url.path == "/all-bids-data"
        form = parse_qs(request.content.decode())
        assert form[FORM_FIELD] == ["fixture-only"]
        payload = json.loads(form["payload"][0])
        return await api(payload.get("page", 1))

    return GemConnector(transport=httpx.MockTransport(handle), request_delay=delay)


def test_cli_permission_gate_and_bounds(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["ingest_gem", "--dry-run"])
    assert ingest_gem.main() == 2
    assert json.loads(capsys.readouterr().out)["error"] == "access_disabled"
    for limits in (
        {"max_pages": 11},
        {"max_records": 101},
        {"max_records": 9},
        {"start_page": 0},
        {"request_delay": float("inf")},
    ):
        with pytest.raises(ValidationError):
            GemRunOptions.model_validate(limits)


def test_dates_use_fallback_and_keep_raw_data_without_inventing_a_timezone() -> None:
    bid = normalize_gem(
        record(73001, final_start_date=[None], b_start_date=["2099-01-02T06:30:00+05:30"])
    )
    auction = normalize_gem(
        record(
            73002,
            auction=True,
            final_start_date="2099-01-02 05:00:00",
            parent_bid_number=bid.reference_number,
        )
    )
    assert bid.starts_at == datetime(2099, 1, 2, 1, tzinfo=UTC)
    assert bid.raw_metadata["final_start_date"] == [None]
    assert auction.starts_at is None and auction.published_on == datetime(2099, 1, 2).date()
    assert auction.raw_metadata["final_start_date"] == "2099-01-02 05:00:00"
    assert (
        auction.tender_type == "reverse_auction"
        and auction.parent_reference == bid.reference_number
    )

    def parse(offset, docs):
        return probe.parse_page(
            {
                "response": {
                    "response": {
                        "start": offset,
                        "numFound": 3,
                        "numFoundExact": True,
                        "docs": docs,
                    }
                }
            }
        )

    first = parse(
        0,
        [
            record(73001, final_start_date=None, b_start_date="2099-01-02T01:00:00Z"),
            record(73002, auction=True, final_start_date="2099-01-02 05:00:00"),
            record(73003, final_start_date=12345),
        ],
    )
    assert first.tenders[0].start_date.field == "b_start_date"
    issues = probe.compare_pages(first, parse(10, []))
    assert "reverse_auction/final_start_date/missing_timezone=1" in issues[0]
    assert "bid/final_start_date/unreadable=1" in issues[0]


@pytest.mark.integration
async def test_bounded_import_replay_update_duplicates_and_private_access(
    gem_settings,
) -> None:
    title = "original"

    async def api(page):
        if page == 1:
            return listing(
                page,
                [
                    record(73101, b_title=title),
                    record(73102, auction=True),
                    *[record(number) for number in range(73103, 73111)],
                ],
            )
        return listing(
            page, [record(73101, b_title="same-run replay"), {}, record(73111)], total=13
        )

    options = GemRunOptions(max_pages=2, max_records=20)
    first = await run_gem(gem_settings, mock_connector(api), options)
    replay = await run_gem(gem_settings, mock_connector(api), options)
    title = "changed"
    updated = await run_gem(gem_settings, mock_connector(api), options)

    assert (
        first.pages_fetched,
        first.records_fetched,
        first.valid_records,
        first.invalid_records,
    ) == (2, 13, 12, 1)
    assert (first.inserted, first.updated, first.unchanged, first.duplicates) == (11, 0, 0, 1)
    assert (replay.inserted, replay.updated, replay.unchanged, replay.duplicates) == (0, 0, 11, 1)
    assert (updated.inserted, updated.updated, updated.unchanged, updated.duplicates) == (
        0,
        1,
        10,
        1,
    )
    assert updated.last_successful_page == 2 and updated.next_page is None
    assert first.requests == 3 and first.request_failures == 0
    assert first.average_request_seconds is not None
    engine = create_database_engine(gem_settings)
    try:
        async with async_sessionmaker(engine)() as db:
            row = await db.scalar(select(Tender).where(Tender.provider_external_id == "73101"))
            assert row is not None and row.raw_metadata["b_title"] == "changed"
            assert await get_tender(db, row.id) is None
            job = await db.get(IngestionJob, updated.run_id)
            assert job is not None and job.connector_checkpoint["duplicates"] == 1
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_ctrl_c_and_resume_preserve_page_and_observation(gem_settings) -> None:
    reached = asyncio.Event()
    pages = []

    async def api(page):
        pages.append(page)
        if page == 2:
            reached.set()
            await asyncio.Future()
        return listing(page, [record(number) for number in range(73201, 73211)])

    options = GemRunOptions(max_pages=2)
    task = asyncio.create_task(run_gem(gem_settings, mock_connector(api), options))
    await asyncio.wait_for(reached.wait(), 5)
    concurrent = await run_gem(gem_settings, mock_connector(api), options)
    assert concurrent.error == "run_in_progress" and concurrent.requests == 0
    task.cancel()
    stopped = await task
    assert pages == [1, 2] and stopped.error == "cancelled"
    assert stopped.inserted == 10 and stopped.next_page == 2 and stopped.last_successful_page == 1

    async def next_api(page):
        assert page == 2
        return listing(page, [record(73201), record(73211)], total=12)

    resumed = await run_gem(
        gem_settings,
        mock_connector(next_api),
        GemRunOptions(resume=stopped.run_id),
    )
    assert (resumed.inserted, resumed.duplicates) == (1, 1)
    assert resumed.next_page is None and resumed.last_successful_page == 2
    assert resumed.run_id != stopped.run_id


@pytest.mark.integration
async def test_dry_run_keeps_database_untouched_and_honors_record_cap(gem_settings) -> None:
    calls = []

    async def api(page):
        calls.append(page)
        return listing(page, [record(73301)] * 9 + [None], total=90)

    report = await run_gem(
        gem_settings,
        mock_connector(api),
        GemRunOptions(start_page=3, max_pages=10, max_records=15, dry_run=True),
    )
    assert calls == [3] and report.run_id is None
    assert (report.valid_records, report.invalid_records, report.duplicates) == (9, 1, 8)
    assert (report.last_successful_page, report.next_page) == (3, 4)
    engine = create_database_engine(gem_settings)
    try:
        async with engine.connect() as db:
            assert (
                await db.scalar(select(Tender.id).where(Tender.provider_external_id == "73301"))
                is None
            )
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_partial_http_failure_commits_previous_page_and_resumes(gem_settings) -> None:
    async def broken(page):
        if page == 2:
            return httpx.Response(503)
        return listing(page, [record(number) for number in range(73401, 73411)])

    report = await run_gem(gem_settings, mock_connector(broken), GemRunOptions())
    assert report.error == "unavailable" and report.status == "failed"
    assert report.request_failures == 1 and report.inserted == 10
    assert report.last_successful_page == 1 and report.next_page == 2

    async def fixed(page):
        assert page == 2
        return listing(page, [record(73412)], total=11)

    resumed = await run_gem(
        gem_settings,
        mock_connector(fixed),
        GemRunOptions(resume=report.run_id),
    )
    assert resumed.status == "succeeded" and resumed.inserted == 1 and resumed.next_page is None


@pytest.mark.integration
async def test_rate_limit_stops_and_blocks_resume_and_new_runs_until_allowed(
    gem_settings,
) -> None:
    calls = []

    async def limited(page):
        calls.append((page, perf_counter()))
        if page == 2:
            return httpx.Response(429, headers={"Retry-After": "120"})
        return listing(page, [record(number) for number in range(73501, 73511)])

    report = await run_gem(gem_settings, mock_connector(limited, delay=0.02), GemRunOptions())
    assert [page for page, _ in calls] == [1, 2]
    assert calls[1][1] - calls[0][1] >= 0.018
    assert report.error == "rate_limited" and report.request_failures == 1
    assert report.inserted == 10 and report.next_page == 2
    assert report.retry_not_before is not None and report.retry_not_before > datetime.now(UTC)
    try:
        for opts in (
            GemRunOptions(resume=report.run_id),
            GemRunOptions(start_page=2, dry_run=True),
        ):
            blocked = await run_gem(gem_settings, mock_connector(limited), opts)
            assert blocked.error == "retry_not_before" and blocked.requests == 0
    finally:
        engine = create_database_engine(gem_settings)
        try:
            async with engine.begin() as db:
                checkpoint = await db.scalar(
                    select(IngestionJob.connector_checkpoint).where(
                        IngestionJob.id == report.run_id
                    )
                )
                assert checkpoint is not None
                await db.execute(
                    update(IngestionJob)
                    .where(IngestionJob.id == report.run_id)
                    .values(connector_checkpoint={**checkpoint, "retry_not_before": None})
                )
                await db.execute(update(DocumentAcquisitionState).values(next_request_at=None))
        finally:
            await engine.dispose()


@pytest.mark.integration
async def test_database_failure_rolls_back_page_and_checkpoint(gem_settings, monkeypatch) -> None:
    async def api(page):
        if page == 1:
            return listing(page, [record(number) for number in range(73601, 73611)])
        return listing(page, [record(73611), record(73612)], total=12)

    original = source_ingestion.upsert_record

    async def fail_page(session, info, item, observed, synced, settings, checkpoint=None):
        result = await original(session, info, item, observed, synced, settings, checkpoint)
        if item.external_id == "73612":
            await session.execute(text("SELECT 1 / 0"))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(source_ingestion, "upsert_record", fail_page)
        failed = await run_gem(gem_settings, mock_connector(api), GemRunOptions())

    assert failed.status == "failed" and failed.request_failures == 0
    assert failed.pages_fetched == 2 and failed.records_fetched == 12
    assert failed.valid_records == failed.inserted == 10
    assert failed.last_successful_page == 1 and failed.next_page == 2

    resumed = await run_gem(gem_settings, mock_connector(api), GemRunOptions(resume=failed.run_id))
    assert resumed.inserted == 2 and resumed.duplicates == 0
    assert resumed.last_successful_page == 2 and resumed.next_page is None


@pytest.mark.parametrize(
    "failure,code",
    [
        (httpx.ConnectTimeout, "connect_timeout"),
        (httpx.ReadTimeout, "read_timeout"),
        (httpx.PoolTimeout, "pool_timeout"),
        (httpx.WriteTimeout, "write_timeout"),
        (httpx.ConnectError, "network"),
    ],
)
async def test_listing_session_timeout_is_specific_and_sanitized(failure, code):
    from app.core.config import Settings
    from app.integrations.tenders.gem_http import ProbeError

    calls = []

    def fail(request):
        calls.append(request.url.path)
        assert request.extensions["timeout"]["connect"] == 15
        raise failure("sensitive upstream response", request=request)

    connector = GemConnector(transport=httpx.MockTransport(fail))
    with pytest.raises(ProbeError) as caught:
        async with connector:
            pytest.fail("Session initialization should have failed")
    assert caught.value.code == code
    assert "sensitive" not in str(caught.value)
    assert calls == ["/all-bids"]
    cfg = Settings(_env_file=None, gem_connect_timeout_seconds=20)
    assert GemConnector(settings=cfg).timeout.connect == 20
    assert GemConnector(settings=cfg, connect_timeout=3).timeout.connect == 3


def test_tls_and_dns_errors_survive_http_wrapping():
    import socket
    import ssl

    from app.integrations.tenders.gem_http import transport_error_code

    for cause, code in [
        (ssl.SSLCertVerificationError(), "tls_certificate_error"),
        (ssl.SSLError(), "tls_error"),
        (socket.gaierror(), "dns_error"),
    ]:
        outer = httpx.ConnectError("network")
        outer.__cause__ = OSError()
        outer.__cause__.__cause__ = cause
        assert transport_error_code(outer) == code


async def test_listing_transport_detail_distinguishes_post_without_leaking_request():
    import errno

    from app.integrations.tenders.gem_http import ProbeError

    async def fail(page):
        raise httpx.ReadError("private payload") from ConnectionResetError(
            errno.ECONNRESET, "sensitive"
        )

    async with mock_connector(fail) as connector:
        with pytest.raises(ProbeError) as caught:
            await connector.fetch_page(1)
    assert caught.value.code == "network"
    assert caught.value.transport == "listing POST · connection reset"


@pytest.mark.parametrize(
    ("failure", "expected"),
    [("disconnect", 2), ("dns", 1), ("tls", 1), ("challenge", 1), ("limited", 1), ("post", 2)],
)
async def test_session_retry_boundaries(failure, expected):
    import socket
    import ssl
    from unittest.mock import AsyncMock

    from app.integrations.tenders.gem_http import ProbeError

    methods = []

    def respond(request):
        methods.append(request.method)
        if failure == "dns":
            raise httpx.ConnectError("lookup") from socket.gaierror()
        if failure == "tls":
            raise httpx.ConnectError("trust") from ssl.SSLCertVerificationError()
        if failure == "challenge":
            return httpx.Response(403)
        if failure == "limited":
            return httpx.Response(429)
        if failure == "post" and request.method == "GET":
            return httpx.Response(
                200,
                text="<html></html>",
                headers={
                    "Content-Type": "text/html",
                    "Set-Cookie": f"{COOKIE}=fixture; Path=/; Secure",
                },
            )
        raise httpx.ConnectError("disconnect")

    connector = GemConnector(transport=httpx.MockTransport(respond))
    reserve = AsyncMock()
    connector.reserve_request = reserve
    with pytest.raises(ProbeError):
        async with connector:
            await connector.fetch_page(1)
    assert len(methods) == reserve.await_count == expected
    assert methods.count("POST") == int(failure == "post")
