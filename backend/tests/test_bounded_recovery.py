from datetime import UTC, datetime, timedelta
from io import BytesIO
from time import perf_counter

import httpx
import pytest
from pdf_fixture import pdf, text_page
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_gem_bounded_ingestion import listing, mock_connector
from test_gem_coordinator import configured as budgeted
from test_gem_document_pipeline import configured, observed, record
from test_integration import isolated_settings as isolated_settings

from app.db.models.document import DocumentAcquisition, DocumentAcquisitionState, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import IngestionJob, Tender, TenderDocument
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, normalize_gem
from app.retrieval.jobs import process_index
from app.services import (
    document_acquisition,
    gem_coordinator,
    gem_documents,
    s3_storage,
    serverless_ingestion,
)
from app.services.document_jobs import process_one
from app.services.source_ingestion import ingest


class Bucket:
    def __init__(self):
        self.objects = {}

    def put_object(self, **params):
        self.objects[params["Key"]] = params["Body"].read()

    def get_object(self, **params):
        data = self.objects[params["Key"]]
        return {"Body": BytesIO(data), "ContentLength": len(data), "ContentType": "application/pdf"}


@pytest.mark.integration
async def test_read_only_bundle_and_document_recovery(isolated_settings, monkeypatch, tmp_path):
    settings = budgeted(
        configured(isolated_settings),
        serverless_ingestion_document_limit=4,
        serverless_ingestion_temp_dir=tmp_path / "writable",
    )
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    rows = [record(i) for i in range(791101, 791105)]
    rows[3]["document_url"] = [
        "/showbidDocument/791104",
        "showbidDocument/791105",
        "/showbidDocument/791104",
    ]
    requests = []

    async def api(page):
        return listing(page, rows, total=len(rows))

    monkeypatch.setattr(gem_coordinator, "GemConnector", lambda **k: mock_connector(api))

    def respond(request):
        requests.append(request.url.path)
        data = pdf(text_page(f"Certificate required for synthetic pump supply {request.url.path}"))
        print("fixture GET", request.url, 200, "application/pdf", len(data))
        return httpx.Response(200, content=data, headers={"Content-Type": "application/pdf"})

    original_download = gem_documents.download_verified

    async def timed(url, *args, **kwargs):
        began = perf_counter()
        stored = await original_download(url, *args, **kwargs)
        print("validated and stored", url, stored.size, round(perf_counter() - began, 3))
        return stored

    monkeypatch.setattr(gem_documents, "download_verified", timed)
    transport = httpx.MockTransport(respond)
    stamp = datetime.now(UTC) - timedelta(hours=2)
    try:
        await ingest(settings, GEM, observed(rows[:1], stamp), normalize_gem)
        assert await gem_documents.run_batch(engine, settings, transport=transport) == 1
        assert await process_one(sessions, settings)
        assert await process_index(sessions, settings)
        requests.clear()
        await ingest(settings, GEM, observed(rows[1:3], stamp), normalize_gem)
        async with sessions.begin() as db:
            await db.execute(delete(TenderDocument).where(TenderDocument.url.endswith("/791102")))
            job = (
                await db.scalars(
                    select(DocumentAcquisition)
                    .join(TenderDocument)
                    .where(TenderDocument.url.endswith("/791103"))
                )
            ).one()
            job.attempts, job.error_code = 1, "read_timeout"
            job.available_at = stamp
        # No directory can be created below a regular file, even when run as root.
        bundle = tmp_path / "bundle"
        bundle.touch()
        for module in (document_acquisition, s3_storage):
            monkeypatch.setattr(module, "WORKSPACE", bundle, raising=False)
        start = perf_counter()
        result = await serverless_ingestion.run_cycle(settings, engine=engine, transport=transport)
        print("cycle", round(perf_counter() - start, 3), result)
        await engine.dispose()
        async with sessions() as db:
            records = (
                await db.execute(
                    select(
                        Tender.reference_number,
                        Tender.provider_external_id,
                        TenderDocument.url,
                        DocumentAcquisition.status,
                        DocumentAcquisition.error_code,
                        DocumentVersion.status,
                        IndexJob.status,
                    )
                    .select_from(Tender)
                    .outerjoin(TenderDocument)
                    .outerjoin(DocumentAcquisition)
                    .outerjoin(DocumentVersion)
                    .outerjoin(IndexJob)
                    .where(Tender.provider_external_id.like("79110%"))
                    .order_by(Tender.reference_number)
                )
            ).all()
        print("db", records)
        metadata = result["stages"][0]["result"]
        assert (
            metadata["records_fetched"],
            metadata["inserted"],
            metadata["discovered"],
            metadata["already_stored"],
        ) == (4, 1, 5, 1)
        assert list(settings.serverless_temp_root.iterdir()) == []
        async with sessions() as db:
            status = await serverless_ingestion.read_status(db, settings)
            assert status["health"] == "healthy"
            assert all(status["timestamps"].values())
        assert len(records) == 5 and all(r[-1] == "ready" for r in records)
        assert len(requests) == 4 and len(set(requests)) == 4
        assert result["acquired"] == result["extracted"] == result["indexed"] == 4
        repeat = await serverless_ingestion.run_cycle(settings, engine=engine, transport=transport)
        assert repeat["acquired"] == 0 and len(requests) == 4
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id.like("79110%")))
            await db.execute(
                delete(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.parametrize(
    ("status", "mime", "body", "code"),
    [
        (200, "text/html", b"<html>Login</html>", "access_restricted"),
        (200, "application/pdf", b"<html>Login</html>", "access_restricted"),
        (200, "application/pdf", b"%PDF-1.7\nbroken\n%%EOF", "invalid_pdf"),
        (200, "application/pdf", b"", "empty_document"),
        (302, "text/html", b"", "access_restricted"),
        (401, "text/html", b"", "access_restricted"),
        (403, "text/html", b"", "access_restricted"),
        (404, "text/html", b"", "document_unavailable"),
        (429, "text/html", b"", "rate_limited"),
        (500, "text/html", b"", "unavailable"),
        (507, "text/html", b"", "unavailable"),
    ],
)
async def test_reject_before_upload(monkeypatch, tmp_path, status, mime, body, code):
    from app.core.config import Settings
    from app.integrations.tenders.gem_http import ProbeError
    from app.services.document_storage import DocumentError

    settings = configured(Settings(_env_file=None, serverless_ingestion_temp_dir=tmp_path))
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    transport = httpx.MockTransport(
        lambda _: httpx.Response(status, headers={"Content-Type": mime}, content=body)
    )
    with pytest.raises((DocumentError, ProbeError)) as exc:
        await document_acquisition.download_verified(
            record(123)["document_url"][0], settings, transport=transport, retry_transport=False
        )
    assert exc.value.code == code and not bucket.objects
    assert not list(tmp_path.iterdir())


def test_urls_must_be_complete_trusted_references():
    assert gem_documents.references(
        {
            "values": [
                "//other.example/showbidDocument/10",
                "http://bidplus.gem.gov.in/showbidDocument/10",
                "/showbidDocument/10?secret=x",
                "see /showbidDocument/10",
                "/showbidDocument/../10",
                "/showradocumentPdf/98",
                "/showbidDocument/12",
                "showbidDocument/12",
            ],
            "b_id": 123,
        }
    ) == {
        "https://bidplus.gem.gov.in/showradocumentPdf/98",
        "https://bidplus.gem.gov.in/showbidDocument/12",
    }


@pytest.mark.integration
async def test_backfill_and_retry_without_listing(isolated_settings, monkeypatch, tmp_path):
    from app.services import document_jobs
    from app.services.document_storage import DocumentError

    settings = budgeted(
        configured(isolated_settings),
        serverless_ingestion_document_limit=3,
        serverless_ingestion_temp_dir=tmp_path,
    )
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    monkeypatch.setattr(
        serverless_ingestion, "coordinate", lambda *_: pytest.fail("unexpected listing")
    )
    requests = []

    def handle(request):
        ident = request.url.path.split("/")[-1]
        requests.append(ident)
        if ident == "792202":
            return httpx.Response(404)
        if ident == "792203" and requests.count(ident) == 1:
            return httpx.Response(503)
        data = pdf(text_page("Testing extraction for pump " + ident))
        return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=data)

    async def cycle(mode):
        result = await serverless_ingestion.run_cycle(
            settings, mode=mode, engine=engine, transport=httpx.MockTransport(handle)
        )
        return {stage["stage"]: stage for stage in result["stages"]}

    try:
        rows = [record(i) for i in range(792201, 792204)]
        rows[0]["document_url"] = ["/showbidDocument/792201"]
        await ingest(settings, GEM, observed(rows, datetime.now(UTC)), normalize_gem)
        async with sessions.begin() as db:
            await db.execute(delete(TenderDocument).where(TenderDocument.url.like("%/79220_")))
            preview = await gem_documents.backfill(
                db, settings, max_tenders=1, max_documents=1, dry_run=True, include_expired=False
            )
            assert preview["documents"] == 1 and not preview["queued"]
        with monkeypatch.context() as scoped:

            async def unavailable(*args):
                raise DocumentError("worker_io_failure", retryable=True)

            scoped.setattr(document_jobs, "extract_in_worker", unavailable)
            first = await cycle("backfill")
        assert first["backfill"]["result"]["queued"] == 3
        assert (
            first["acquire"]["documents"]
            == first["acquire"]["retry"]
            == first["acquire"]["unavailable"]
            == 1
        )
        assert first["extract"]["documents"] == 0 and first["extract"]["retry"] == 1
        async with sessions.begin() as db:
            job = (
                await db.scalars(
                    select(DocumentAcquisition)
                    .join(TenderDocument)
                    .where(TenderDocument.url.endswith("792203"))
                )
            ).one()
            job.status, job.attempts = "failed", settings.document_max_attempts
            version = (
                await db.scalars(
                    select(DocumentVersion)
                    .join(TenderDocument)
                    .where(TenderDocument.url.endswith("792201"))
                )
            ).one()
            version.status, version.attempts = "failed", version.max_attempts
        second = await cycle("retry")
        assert second["retry"]["result"]["retry_download"] == 1
        assert second["retry"]["result"]["retry_extract"] == 1
        assert second["extract"]["documents"] == second["index"]["documents"] == 2
        assert sorted(requests) == ["792201", "792202", "792203", "792203"]
        async with sessions.begin() as db:
            await db.execute(delete(IndexJob).where(IndexJob.version_id == version.id))
        third = await cycle("backfill")
        assert (
            third["backfill"]["result"]["missing_index"] == 1 and third["index"]["documents"] == 1
        )
        assert len(requests) == 4
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id.like("79220%")))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_serverless_bound_ocr_budget_and_restriction(
    isolated_settings, monkeypatch, tmp_path
):
    settings = budgeted(
        configured(isolated_settings),
        serverless_ingestion_document_limit=1,
        gem_approved_documents_per_batch=1,
        serverless_ingestion_temp_dir=tmp_path,
    )
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    calls = []

    def serve(request):
        calls.append(request.url.path)
        if len(calls) > 1:
            return httpx.Response(403)
        return httpx.Response(
            200,
            headers={"Content-Type": "application/pdf"},
            content=pdf(b"q 100 0 0 100 10 10 cm BI /W 1 /H 1 /BPC 8 /CS /G ID \xff EI Q"),
        )

    async def run(cfg):
        result = await serverless_ingestion.run_cycle(
            cfg, mode="backfill", engine=engine, transport=httpx.MockTransport(serve)
        )
        return {s["stage"]: s for s in result["stages"]}

    try:
        rows = [record(793301), record(793302), record(793303, False)]
        await ingest(settings, GEM, observed(rows, datetime.now(UTC)), normalize_gem)
        first = await run(settings)
        assert first["acquire"]["documents"] == 1 and first["extract"]["ocr"] == 1
        assert first["extract"]["documents"] == first["index"]["documents"] == 0
        limited = await run(settings.model_copy(update={"serverless_ingestion_document_limit": 5}))
        assert limited["acquire"]["blocked"] == "batch_document_budget"
        assert limited["acquire"]["attempts"] == 1 and limited["acquire"]["documents"] == 0
        assert len(calls) == 1
        cfg = settings.model_copy(update={"gem_approved_documents_per_batch": 2})
        restricted = await run(cfg)
        assert restricted["acquire"]["restricted"] == 1 and restricted["acquire"]["documents"] == 0
        paused = await run(cfg)
        assert paused["acquire"]["blocked"] == "access_restricted" and len(calls) == 2
        async with sessions() as db:
            status = await serverless_ingestion.read_status(db, settings)
            assert status["health"] == "access_restricted" and status["ocr_required"] == 1
            assert status["unverified_links"] == 1
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id.like("79330%")))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_fetch_only_recovers_initial_connection_and_stores_once(
    isolated_settings, monkeypatch, tmp_path
):
    settings = budgeted(configured(isolated_settings), serverless_ingestion_temp_dir=tmp_path)
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    calls = []

    async def api(page):
        return listing(page, [record(791201)], total=1)

    connector = mock_connector(api)
    original = connector.transport

    async def listing_transport(request):
        calls.append(request.method)
        if len(calls) == 1:
            raise httpx.ConnectError("synthetic disconnect")
        return await original.handle_async_request(request)

    connector.transport = httpx.MockTransport(listing_transport)
    monkeypatch.setattr(gem_coordinator, "GemConnector", lambda **k: connector)

    def respond(request):
        assert request.url.path == "/showbidDocument/791201"
        calls.append("PDF")
        return httpx.Response(
            200, content=pdf(text_page("GeM fixture")), headers={"Content-Type": "application/pdf"}
        )

    transport = httpx.MockTransport(respond)
    try:
        for expected in (1, 0):
            result = await serverless_ingestion.run_cycle(
                settings, mode="fetch", engine=engine, transport=transport
            )
            assert result["status"] == "ok"
            assert [s["stage"] for s in result["stages"]] == ["coordinate", "acquire"]
            assert result["acquired"] == expected
            assert result["remaining"]["pending_extraction"] >= 1
            assert result["extracted"] == result["indexed"] == result["analyzed"] == 0
        assert calls == ["GET", "GET", "POST", "PDF"]
        assert len(bucket.objects) == 1
        async with sessions() as db:
            state = await db.get(DocumentAcquisitionState, "gem")
            assert state.coordination["daily_requests"] == 4
            assert state.coordination["serverless_lease_owner"] is None
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id == "791201"))
            await db.execute(
                delete(IngestionJob).where(
                    IngestionJob.connector_checkpoint["stream"].astext.startswith("scheduled-head:")
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


async def test_fetch_only_requires_all_source_gates():
    from app.core.config import Settings

    settings = budgeted(configured(Settings(_env_file=None)))
    for overrides in (
        {"gem_live_authorized": False},
        {"fetch_data": False},
        {"gem_approved_requests_per_day": 0},
        {"storage_backend": "local"},
    ):
        result = await serverless_ingestion.run_cycle(
            settings.model_copy(update=overrides), mode="fetch"
        )
        assert result["stop_reason"] == "acquisition_disabled" and not result["stages"]


@pytest.mark.parametrize(
    ("cover", "code"),
    [
        ("RA No: GEM/2099/R/4500", None),
        ("RA No: GEM / 2099 / R / 4500   Bid GEM/2099/B/12", None),
        ("Auction GEM/2099/R/45001", "auction_reference_mismatch"),
        ("GEM/2099/R/4500 and GEM/2099/R/9999", "auction_reference_mismatch"),
        ("Bid No. GEM/2099/B/4500", "auction_reference_missing"),
        ("GEM/2099/R/4500X", "auction_reference_missing"),
    ],
)
def test_auction_cover_numbers(cover, code):
    from app.services.document_storage import DocumentError

    if code:
        with pytest.raises(DocumentError) as error:
            document_acquisition.check_auction_cover(cover, "GEM/2099/R/4500")
        assert error.value.code == code
    else:
        document_acquisition.check_auction_cover(cover, "GEM/2099/R/4500")


@pytest.mark.integration
async def test_existing_auction_backfill_confirmation_and_embedding_handoff(
    isolated_settings, monkeypatch, tmp_path
):
    from app.retrieval import jobs

    disabled = budgeted(
        configured(isolated_settings),
        serverless_ingestion_document_limit=3,
        serverless_ingestion_temp_dir=tmp_path,
    )
    cfg = disabled.model_copy(update={"gem_verify_auction_pdfs": True})
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    rows = [
        {**record(799400 + i, False), "b_bid_number": [f"GEM/2099/R/{4500 + i}"]} for i in range(5)
    ]
    rows[3]["tender_status"] = "closed"
    rows[4]["b_bid_number"] = "GEM/2099/B/4504"
    calls = []

    def serve(request):
        calls.append(request.url.path)
        assert request.method == "GET" and request.url.host == "bidplus.gem.gov.in"
        data = {
            "/showradocumentPdf/799400": pdf(
                text_page("RA No: GEM/2099/R/4500"), text_page("Synthetic pump supply")
            ),
            "/showradocumentPdf/799401": pdf(text_page("RA No: GEM/2099/R/4500")),
            "/showradocumentPdf/799402": pdf(
                text_page("No cover number"), text_page("GEM/2099/R/4502")
            ),
        }[request.url.path]
        return httpx.Response(200, content=data, headers={"Content-Type": "application/pdf"})

    async def run(settings):
        return await serverless_ingestion.run_cycle(
            settings, mode="backfill", engine=engine, transport=httpx.MockTransport(serve)
        )

    async def pause_provider(_settings):
        return "embedding_rate_limit"

    try:
        result = await ingest(disabled, GEM, observed(rows, datetime.now(UTC)), normalize_gem)
        assert result.inserted == 5
        assert (await run(disabled))["acquired"] == 0 and not calls
        async with sessions() as db:
            before = await serverless_ingestion.read_status(db, cfg)
            assert before["remaining_documents"] >= 3 and before["auction_verification_enabled"]
        with monkeypatch.context() as m:
            m.setattr(jobs, "embedding_block", pause_provider)
            first = await run(cfg)
        assert first["acquired"] == first["extracted"] == 1
        assert first["index_error"] == "embedding_rate_limit"
        stage = next(s for s in first["stages"] if s["stage"] == "acquire")
        assert stage["attempts"] == 3
        assert stage["errors"] == {"auction_reference_mismatch": 1, "auction_reference_missing": 1}
        assert len(bucket.objects) == 1 and len(calls) == 3
        async with sessions() as db:
            states = (
                await db.execute(
                    select(
                        Tender.catalog_visible,
                        TenderDocument.processing_status,
                        TenderDocument.assistant_searchable,
                        DocumentVersion.status,
                        IndexJob.status,
                    )
                    .select_from(Tender)
                    .join(TenderDocument)
                    .outerjoin(DocumentVersion)
                    .outerjoin(IndexJob)
                    .where(Tender.provider_external_id.like("79940%"))
                    .order_by(Tender.provider_external_id)
                )
            ).all()
            assert states[0] == (False, "linked", False, "completed", "queued")
            assert states[1:] == [(False, "unverified", False, None, None)] * 4
        again = await run(cfg)
        assert again["indexed"] == 1 and again["acquired"] == 0 and len(calls) == 3
        async with sessions() as db:
            job = (
                await db.scalars(
                    select(IndexJob)
                    .join(DocumentVersion)
                    .join(TenderDocument)
                    .where(TenderDocument.url.endswith("/799400"))
                )
            ).one()
            assert job.status == "ready" and job.chunk_count == job.embedded_count > 0
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id.like("79940%")))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_auction_auto_queue_and_block_untrusted_responses(
    isolated_settings, monkeypatch, tmp_path
):
    cfg = budgeted(
        configured(isolated_settings),
        gem_verify_auction_pdfs=True,
        serverless_ingestion_temp_dir=tmp_path,
    )
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)
    row = {**record(799501, False), "b_bid_number": "GEM/2099/R/4501"}
    calls = []

    def denied(request):
        calls.append(request.url.path)
        return httpx.Response(403)

    try:
        await ingest(cfg, GEM, observed([row], datetime.now(UTC)), normalize_gem)
        async with sessions() as db:
            assert (await serverless_ingestion.read_status(db, cfg))["pending_downloads"] >= 1
        transport = httpx.MockTransport(denied)
        assert await gem_documents.run_batch(engine, cfg, transport=transport) == 1
        assert await gem_documents.run_batch(engine, cfg, transport=transport) == 0
        assert calls == ["/showradocumentPdf/799501"] and not bucket.objects
        async with sessions() as db:
            assert (await db.get(DocumentAcquisitionState, "gem")).pause_code == "access_restricted"
            assert (
                await db.scalar(
                    select(TenderDocument.processing_status).where(
                        TenderDocument.url.endswith("/799501")
                    )
                )
                == "unverified"
            )
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id == "799501"))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_auction_same_window_cron_resumes_without_listing_or_duplicate_download(
    isolated_settings, monkeypatch, tmp_path
):
    from app.services.gem_budget import GeMProgress, locked_state

    disabled = budgeted(
        configured(isolated_settings),
        serverless_ingestion_document_limit=1,
        serverless_ingestion_temp_dir=tmp_path,
    )
    cfg = disabled.model_copy(update={"gem_verify_auction_pdfs": True})
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    bucket = Bucket()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *a, **k: bucket)

    def no_listing(**kwargs):
        pytest.fail("Must reuse the existing coordination window")

    monkeypatch.setattr(gem_coordinator, "GemConnector", no_listing)
    calls = []

    def serve(request):
        calls.append(request.url.path)
        return httpx.Response(
            200,
            content=pdf(text_page("Auction GEM/2099/R/4601")),
            headers={"Content-Type": "application/pdf"},
        )

    try:
        rows = [
            {
                **record(799601, False),
                "b_bid_number": ["GEM/2099/R/4601"],
                "b_id": [799601],
                "id": "799601",
            }
        ]
        await ingest(disabled, GEM, observed(rows, datetime.now(UTC)), normalize_gem)
        for expected in (1, 0):
            async with sessions.begin() as db:
                state = await locked_state(db)
                progress = GeMProgress.model_validate(state.coordination)
                progress.last_coordinated = datetime.now(UTC)
                state.coordination = progress.model_dump(mode="json")
            result = await serverless_ingestion.run_cycle(
                cfg, trigger="cron", engine=engine, transport=httpx.MockTransport(serve)
            )
            assert result["stages"][0]["result"]["status"] == "already_coordinated"
            assert result["acquired"] == result["extracted"] == result["indexed"] == expected
            assert calls == ["/showradocumentPdf/799601"]
        assert len(bucket.objects) == 1
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id == "799601"))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()
