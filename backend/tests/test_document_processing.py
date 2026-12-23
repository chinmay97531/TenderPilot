import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pdf_fixture import pdf, table_page, text_page
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem_http import ProbeError
from app.main import create_app
from app.retrieval.jobs import process_index
from app.schemas.documents import Extraction
from app.services.document_acquisition import download_verified, import_local, reference_url
from app.services.document_jobs import claim_job, complete, enqueue_again, process_one
from app.services.document_storage import WORKSPACE, DocumentError, LocalDocumentStorage, local_file
from app.services.pdf_extract import extract, normalize_text


def test_storage_validates_and_deduplicates(tmp_path):
    store = LocalDocumentStorage(tmp_path)
    data = pdf(table_page())
    first = store.store(io.BytesIO(data), 20_000)
    assert store.store(io.BytesIO(data), 20_000) == first
    assert store.path(first.key).read_bytes() == data
    assert list(tmp_path.iterdir()) == [store.path(first.key)]
    with pytest.raises(DocumentError, match="size_limit"):
        store.store(io.BytesIO(data), 5)
    with pytest.raises(DocumentError, match="invalid_pdf"):
        store.store(io.BytesIO(b"<html>"), 20_000)
    with pytest.raises(DocumentError, match="invalid_storage_key"):
        store.path("../danger.pdf")
    with pytest.raises(DocumentError, match="invalid_local_path"):
        local_file(Path("/etc/passwd"))


@pytest.mark.parametrize(
    "url",
    [
        "http://bidplus.gem.gov.in/showbidDocument/123",
        "https://bidplus.gem.gov.in.evil.test/showbidDocument/123",
        "https://bidplus.gem.gov.in@127.0.0.1/showbidDocument/123",
        "https://bidplus.gem.gov.in/showbidDocument/123?url=http://localhost",
        "https://bidplus.gem.gov.in:443/showbidDocument/123",
        "https://bidplus.gem.gov.in/showbidDocumentPdf/123",
    ],
)
def test_remote_reference_requires_exact_issuer(url):
    with pytest.raises(DocumentError, match="untrusted_document_reference"):
        reference_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://bidplus.gem.gov.in/showbidDocument/123",
        "https://bidplus.gem.gov.in/showradocumentPdf/456",
    ],
)
def test_remote_reference_accepts_bid_and_reverse_auction_paths(url):
    assert reference_url(url) == url


async def test_remote_stream_rejects_redirect_and_wrong_mime():
    url = "https://bidplus.gem.gov.in/showbidDocument/123"
    settings = Settings(_env_file=None)
    seen = []

    def redirect(request):
        seen.append(request.url)
        return httpx.Response(302, headers={"Location": "http://localhost/other"})

    with pytest.raises(DocumentError, match="access_disabled"):
        await download_verified(url, settings, transport=httpx.MockTransport(redirect))
    assert not seen
    settings = Settings(
        _env_file=None,
        fetch_data=True,
        gem_live_authorized=True,
        gem_approved_documents_per_batch=0,
        gem_approved_requests_per_day=0,
        gem_approved_request_delay_seconds=0,
    )
    with pytest.raises(ProbeError) as error:
        await download_verified(url, settings, transport=httpx.MockTransport(redirect))
    assert error.value.code == "access_restricted"
    assert len(seen) == 1
    with pytest.raises(DocumentError, match="invalid_document_response"):
        await download_verified(
            url,
            settings,
            transport=httpx.MockTransport(lambda _: httpx.Response(200, text="not a PDF")),
        )
    with pytest.raises(DocumentError, match="empty_document"):
        await download_verified(
            url,
            settings,
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200,
                    headers={"Content-Type": "application/pdf", "Content-Length": "0"},
                    content=b"",
                )
            ),
        )


def test_pdf_page_table_unicode_and_limits(tmp_path):
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(pdf(table_page(), b"", text_page("AAAAAA"), unicode_text=True))
    result = extract(path, 3, 512)
    assert [page.method for page in result.pages] == ["native", "blank", "native"]
    assert result.pages[0].tables[0].rows[1] == ["Pump", "12"]
    assert result.pages[2].original_text == "हहहहहह"
    assert normalize_text("  नमस्ते\t ₹  \r\n  50 ") == "नमस्ते ₹\n50"
    assert extract(path, 1, 512).error_code == "page_limit"
    path.write_bytes(pdf(text_page("fixture active payload"), active=True))
    assert extract(path, 3, 512).error_code == "active_pdf_content"
    path.write_bytes(b"%PDF-1.4\nnot a document\n%%EOF\n")
    assert extract(path, 3, 512).error_code == "invalid_pdf"
    path.write_bytes(pdf(b""))
    assert extract(path, 3, 512).error_code == "no_extractable_text"
    path.write_bytes(pdf(b"q 100 0 0 100 10 10 cm BI /W 1 /H 1 /BPC 8 /CS /G ID \xff EI Q"))
    assert extract(path, 3, 512).status == "ocr_required"


def test_encrypted_and_partial_pdfs(tmp_path, monkeypatch):
    path = tmp_path / "document.pdf"
    path.write_bytes(pdf(text_page("Password protected fixture"), encrypted=True))
    assert extract(path, 5, 512).error_code == "encrypted_pdf"

    monkeypatch.setattr("app.services.pdf_extract.PAGE_TEXT_LIMIT", 24)
    path.write_bytes(
        pdf(
            text_page("This page exceeds the configured extraction budget"),
            text_page("Second page text"),
        )
    )
    result = extract(path, 5, 512)
    assert result.status == "partial"
    assert result.pages[0].warnings == ["page_text_limit"]
    assert result.pages[1].normalized_text == "Second page text"


@pytest.mark.integration
async def test_versions_jobs_and_document_authorization(isolated_settings):
    suffix = uuid4().hex
    root = WORKSPACE / "local-data" / "phase56-test" / suffix
    root.mkdir(parents=True)
    upload = root / "source.pdf"
    settings = isolated_settings.model_copy(
        update={
            "document_storage_path": root / "store",
            "dev_catalog_enabled": True,
            "dev_catalog_token": SecretStr("a" * 64),
            "app_env": "development",
            "rag_enabled": True,
            "rag_provider": "mock",
            "rag_model": "synthetic-pdf-extraction",
        }
    )
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as session:
            source = TenderSource(
                key=suffix[:16], name="Synthetic document source", homepage="https://example.test/"
            )
            session.add(source)
            await session.flush()
            now = datetime.now(UTC)
            tender = Tender(
                source_key=source.key,
                external_id="1",
                reference_number="SYNTH-1",
                title="Synthetic PDF tender",
                official_url=source.homepage,
                listing_url=source.homepage,
                source_observed_at=now,
                last_synced_at=now,
                fingerprint="a" * 64,
                catalog_visible=False,
            )
            session.add(tender)
            await session.flush()
            upload.write_bytes(pdf(table_page(), text_page("Second page inspection requirements")))
            first = await import_local(session, settings, tender.id, upload, "boq")
            again = await import_local(session, settings, tender.id, upload, "boq")
            upload.write_bytes(pdf(text_page("Changed contents for a new version")))
            second = await import_local(session, settings, tender.id, upload, "boq")
            assert first.id == again.id and second.version_number == 2
        async with sessions.begin() as session:
            old = await claim_job(session, settings)
            assert old is not None
            stale = await session.get(DocumentVersion, old.id)
            assert stale is not None
            stale.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        assert await process_one(sessions, settings)
        assert await process_one(sessions, settings)
        assert not await process_one(sessions, settings)
        assert not (root / "store" / "result.json").exists()
        async with sessions.begin() as session:
            await complete(
                session, old, Extraction(status="failed", page_count=0, pages=[], metadata={}), None
            )
            states = list(
                await session.scalars(
                    select(DocumentVersion.status).where(
                        DocumentVersion.id.in_([first.id, second.id])
                    )
                )
            )
            assert all(state in {"completed", "partial"} for state in states)
            queued = await session.scalars(
                select(IndexJob.status).where(IndexJob.version_id.in_([first.id, second.id]))
            )
            assert queued.all() == ["queued", "queued"]
        assert await process_index(sessions, settings)
        assert await process_index(sessions, settings)
        app = create_app(settings)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as client,
        ):
            base = (
                f"/api/v1/development/tenders/{tender.id}/documents/{first.document_id}/{first.id}"
            )
            authorized = {"Authorization": "Bearer " + "a" * 64}
            assert (await client.get(base + "/content")).status_code == 401
            assert (
                await client.get(base.replace("/development", "") + "/content", headers=authorized)
            ).status_code == 404
            wrong = base.replace(str(tender.id), str(uuid4()))
            assert (await client.get(wrong + "/content", headers=authorized)).status_code == 404
            pages = await client.get(base + "/pages", params={"page": 2}, headers=authorized)
            assert pages.json()["items"][0]["page_number"] == pages.json()["total"] == 2
            index = await client.get(base + "/index", headers=authorized)
            assert index.json()["job"]["status"] == "ready"
            rebuilt = await client.post(base + "/index", headers=authorized)
            assert rebuilt.status_code == 202 and rebuilt.json()["job"]["status"] == "queued"
            part = await client.get(base + "/content", headers={**authorized, "Range": "bytes=0-4"})
            assert part.status_code == 206 and part.content == b"%PDF-"
            assert part.headers["Cache-Control"] == "private, no-store"
        async with sessions.begin() as session:
            assert await enqueue_again(session, first.id, reprocess=True)
            assert not await enqueue_again(session, first.id, reprocess=True)
            failed = await claim_job(session, settings)
            assert failed is not None
            await complete(
                session, failed, None, DocumentError("processing_timeout", retryable=True)
            )
            retry = await session.get(DocumentVersion, failed.id)
            assert retry is not None
            assert retry.status == "queued" and retry.attempts == 1
            assert retry.available_at > datetime.now(UTC)
    finally:
        await engine.dispose()


def test_scan_review_preserves_sparse_native_header_and_requires_review(monkeypatch):
    from app.modules import review_scan

    image = b"q 400 0 0 300 0 0 cm BI /W 1 /H 1 /BPC 8 /CS /G ID \xff EI Q"
    document = pdf(
        text_page("Eligible annual turnover"), text_page("Scanned header only") + b"\n" + image
    )
    monkeypatch.setattr(review_scan, "recognize", lambda page: "unverified candidate")
    result = review_scan.review(document, 2)
    assert result["page"] == 2 and result["review"] == "candidate"
    assert "Scanned header only" in result["native"]
    assert result["text"] == "unverified candidate"
    for data, page in [(document, 1), (document, 0), (document, 3), (pdf(image, active=True), 1)]:
        with pytest.raises(ValueError):
            review_scan.review(data, page)
