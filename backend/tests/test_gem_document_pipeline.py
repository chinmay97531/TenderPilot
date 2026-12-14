from datetime import UTC, datetime, timedelta

import httpx
import pytest
from botocore.stub import Stubber
from pdf_fixture import pdf, text_page
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings
from test_s3_storage import client, expect_put, get_response, metadata

from app.db.models.document import DocumentAcquisition, DocumentAcquisitionState, DocumentVersion
from app.db.models.retrieval import ChunkEmbedding, IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GEM, normalize_gem
from app.integrations.tenders.source import ObservedPage, SourcePage
from app.repositories.acquisition_metrics import read_acquisition_metrics
from app.retrieval.jobs import process_index
from app.services import gem_documents, s3_storage
from app.services.document_jobs import process_one
from app.services.serverless_ingestion import acquire_lease, release_lease
from app.services.source_ingestion import ingest


def record(number, confirmed=True):
    url = f"https://bidplus.gem.gov.in/showbidDocument/{number}"
    value = {
        "b_id": number,
        "b_bid_number": f"GEM/2099/B/{number}",
        "tender_status": "open",
        "final_end_date_sort": "2099-03-10T10:00:00Z",
    }
    if confirmed:
        value["document_url"] = [url]
    return value


async def observed(records, stamp):
    yield ObservedPage(SourcePage(records, 0, len(records), True, None), stamp, 1)


def configured(isolated):
    return isolated.model_copy(
        update={
            "fetch_data": True,
            "gem_live_authorized": True,
            "storage_backend": "s3",
            "aws_s3_bucket": "fixture-documents",
            "aws_region": "us-east-2",
            "rag_enabled": True,
            "rag_provider": "mock",
            "rag_model": "mock-v1",
            "rag_dimensions": 768,
            "gem_document_batch_size": 1,
        }
    )


@pytest.mark.integration
async def test_verified_pipeline_stores_extracts_indexes_and_never_auto_publishes(
    isolated_settings, monkeypatch
):
    settings = configured(isolated_settings)
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    sdk = client()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *_args, **_kwargs: sdk)
    stamp = datetime.now(UTC)
    number = 780001
    fixture = record(number)
    data = pdf(text_page("Synthetic pumps require an installation certificate."))
    key, checksum = metadata(data)
    requests = []

    def respond(request):
        requests.append(request.url.path)
        return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=data)

    transport = httpx.MockTransport(respond)
    try:
        first = await ingest(
            settings, GEM, observed([fixture, record(number + 1, False)], stamp), normalize_gem
        )
        assert first.inserted == 2
        await ingest(
            settings, GEM, observed([fixture], stamp + timedelta(seconds=1)), normalize_gem
        )
        async with sessions() as db:
            tender = (
                await db.scalars(select(Tender).where(Tender.provider_external_id == str(number)))
            ).one()
            doc = (
                await db.scalars(
                    select(TenderDocument).where(TenderDocument.tender_id == tender.id)
                )
            ).one()
            doc_id = doc.id
            assert not tender.catalog_visible and not doc.assistant_searchable
            assert (await db.scalar(select(func.count()).select_from(DocumentAcquisition))) == 1
        for flag in ("fetch_data", "gem_live_authorized"):
            assert (
                await gem_documents.run_batch(
                    engine, settings.model_copy(update={flag: False}), transport=transport
                )
                == 0
            )
        assert not requests
        with Stubber(sdk) as stub:
            expect_put(stub, data, key, checksum)
            get_response(stub, data, key)
            assert (
                await gem_documents.run_batch(engine, settings, scheduled=True, transport=transport)
                == 1
            )
            assert await gem_documents.run_batch(engine, settings, transport=transport) == 0
            async with sessions.begin() as db:
                await db.execute(
                    update(DocumentVersion)
                    .where(DocumentVersion.document_id == doc_id)
                    .values(available_at=datetime(1999, 1, 1, tzinfo=UTC))
                )
            assert await process_one(sessions, settings)
            assert await process_index(sessions, settings)
            stub.assert_no_pending_responses()
        assert requests == [f"/showbidDocument/{number}"]
        async with sessions() as db:
            version = (
                await db.scalars(
                    select(DocumentVersion).where(DocumentVersion.document_id == doc_id)
                )
            ).one()
            index = await db.scalar(select(IndexJob).where(IndexJob.version_id == version.id))
            assert (version.status, index.status) == ("completed", "ready")
            assert await db.scalar(select(func.count()).select_from(ChunkEmbedding))
            monitor = await read_acquisition_metrics(db, settings)
            assert (
                monitor.downloaded == 1
                and monitor.last_scheduled
                and monitor.download_requests == 1
            )
        # A later revision can recheck the same observed URL. A changed body is a new version.
        updated = {**fixture, "corrigendum": True}
        await ingest(settings, GEM, observed([updated], stamp + timedelta(hours=2)), normalize_gem)
        newer = pdf(text_page("Synthetic revised installation certificate."))
        new_key, new_checksum = metadata(newer)
        async with sessions.begin() as db:
            await db.execute(update(DocumentAcquisitionState).values(next_request_at=None))
            await db.execute(
                update(DocumentAcquisition)
                .where(DocumentAcquisition.document_id == doc_id)
                .values(available_at=datetime.now(UTC) - timedelta(seconds=1))
            )
        with Stubber(sdk) as stub:
            expect_put(stub, newer, new_key, new_checksum)
            assert (
                await gem_documents.run_batch(
                    engine,
                    settings,
                    transport=httpx.MockTransport(
                        lambda _: httpx.Response(
                            200, headers={"Content-Type": "application/pdf"}, content=newer
                        )
                    ),
                )
                == 1
            )
        async with sessions() as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(DocumentVersion)
                    .where(DocumentVersion.document_id == doc_id)
                )
                == 2
            )
    finally:
        async with sessions.begin() as db:
            await db.execute(
                delete(Tender).where(
                    Tender.provider_external_id.in_((str(number), str(number + 1)))
                )
            )
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_backfill_resumes_retries_and_honors_source_pause(isolated_settings):
    settings = configured(isolated_settings)
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    number = 780011
    try:
        await ingest(
            settings, GEM, observed([record(number, False)], datetime.now(UTC)), normalize_gem
        )
        async with sessions.begin() as db:
            doc = (
                await db.scalars(
                    select(TenderDocument).where(TenderDocument.url.endswith(str(number)))
                )
            ).one()
            doc.processing_status = "linked"
            doc_id = doc.id
            # Bound this fixture run to the intended row on a shared integration database.
            await db.flush()
            await gem_documents.enqueue(db, settings, doc_id, datetime.now(UTC))
        requests = []

        def limited(request):
            requests.append(request.url.path)
            return httpx.Response(429, headers={"Retry-After": "120"})

        assert (
            await gem_documents.run_batch(engine, settings, transport=httpx.MockTransport(limited))
            == 1
        )
        assert (
            await gem_documents.run_batch(engine, settings, transport=httpx.MockTransport(limited))
            == 0
        )
        assert requests == [f"/showbidDocument/{number}"]
        async with sessions.begin() as db:
            row = await db.get(DocumentAcquisition, doc_id)
            assert row.status == "queued" and row.attempts == 1
            assert row.available_at > datetime.now(UTC) + timedelta(seconds=105)
            state = await db.get(DocumentAcquisitionState, "gem")
            state.next_request_at = None
            row.available_at = datetime.now(UTC) - timedelta(seconds=1)
        # Commit the serverless lease so the independent batch session sees it.
        async with sessions.begin() as db:
            lease = await acquire_lease(
                db, owner="serverless", until=datetime.now(UTC) + timedelta(minutes=5)
            )
            assert lease is not None
        assert (
            await gem_documents.run_batch(engine, settings, transport=httpx.MockTransport(limited))
            == 0
        )
        assert requests == [f"/showbidDocument/{number}"]
        async with sessions.begin() as db:
            await release_lease(db, owner="serverless")
        assert (
            await gem_documents.run_batch(
                engine, settings, transport=httpx.MockTransport(lambda _: httpx.Response(403))
            )
            == 1
        )
        async with sessions.begin() as db:
            state = await db.get(DocumentAcquisitionState, "gem")
            assert state.pause_code == "access_restricted"
            state.next_request_at = None
        assert (
            await gem_documents.run_batch(engine, settings, transport=httpx.MockTransport(limited))
            == 0
        )
        async with sessions.begin() as db:
            await gem_documents.retry_failed(db, 1, resume_source=True)
            await db.delete(await db.get(DocumentAcquisition, doc_id))
            await db.execute(
                update(Tender)
                .where(Tender.provider_external_id == str(number))
                .values(closes_at=datetime.now(UTC) + timedelta(minutes=10))
            )
        async with sessions.begin() as db:
            plan = await gem_documents.backfill(
                db,
                settings,
                max_tenders=1,
                max_documents=1,
                include_expired=False,
                dry_run=True,
            )
            assert plan == {
                "documents": 1,
                "tenders": 1,
                "queued": 0,
                "maximum_download_bytes": settings.document_max_bytes,
            }
            assert await db.get(DocumentAcquisition, doc_id) is None
            assert (
                await gem_documents.backfill(
                    db,
                    settings,
                    max_tenders=1,
                    max_documents=1,
                    include_expired=False,
                    dry_run=False,
                )
            )["queued"] == 1
        async with sessions() as db:
            assert await db.get(DocumentAcquisition, doc_id)
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id == str(number)))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()


@pytest.mark.integration
async def test_download_and_s3_failures_keep_a_retryable_job(isolated_settings, monkeypatch):
    settings = configured(isolated_settings)
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    sdk = client()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *_args, **_kwargs: sdk)
    number = 780021
    data = pdf(text_page("Synthetic retry notice"))
    key, checksum = metadata(data)

    def timed_out(request):
        raise httpx.ReadTimeout("Synthetic timeout", request=request)

    pdf_response = httpx.MockTransport(
        lambda _: httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=data)
    )
    try:
        await ingest(settings, GEM, observed([record(number)], datetime.now(UTC)), normalize_gem)
        async with sessions() as db:
            doc_id = await db.scalar(
                select(TenderDocument.id)
                .join(Tender)
                .where(Tender.provider_external_id == str(number))
            )
            assert doc_id is not None

        async def check_retry(code, attempts):
            async with sessions.begin() as db:
                job = await db.get(DocumentAcquisition, doc_id)
                assert (job.status, job.error_code, job.attempts) == ("queued", code, attempts)
                assert job.claim is None and job.lease_until is None
                version = await db.scalar(
                    select(DocumentVersion.id).where(DocumentVersion.document_id == doc_id)
                )
                assert version is None
                assert job.available_at > datetime.now(UTC)
                job.available_at = datetime.now(UTC)
                (await db.get(DocumentAcquisitionState, "gem")).next_request_at = None

        assert (
            await gem_documents.run_batch(
                engine, settings, transport=httpx.MockTransport(timed_out)
            )
            == 1
        )
        await check_retry("document_transport_failed", 1)
        with Stubber(sdk) as stub:
            stub.add_client_error("put_object", "ServiceUnavailable", http_status_code=503)
            assert await gem_documents.run_batch(engine, settings, transport=pdf_response) == 1
            await check_retry("storage_upload_failed", 2)
            expect_put(stub, data, key, checksum)
            assert await gem_documents.run_batch(engine, settings, transport=pdf_response) == 1
            stub.assert_no_pending_responses()
        async with sessions() as db:
            job = await db.get(DocumentAcquisition, doc_id)
            assert (job.status, job.error_code) == ("stored", None)
            version = (
                await db.scalars(
                    select(DocumentVersion).where(DocumentVersion.document_id == doc_id)
                )
            ).one()
            assert version.status == "queued" and version.sha256
    finally:
        async with sessions.begin() as db:
            await db.execute(delete(Tender).where(Tender.provider_external_id == str(number)))
            await db.execute(delete(DocumentAcquisitionState))
        await engine.dispose()
