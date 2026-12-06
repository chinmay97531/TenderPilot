from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

import httpx
import pytest
from pgvector.sqlalchemy import Vector
from phase8_fixtures import synthetic
from pydantic import SecretStr
from rag_evaluation import CASES
from sqlalchemy import bindparam, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import TenderDocument
from app.db.session import create_database_engine
from app.main import create_app
from app.retrieval.chunking import chunk_pages
from app.retrieval.jobs import enqueue, process_index
from app.retrieval.provider import EmbeddingError, MockEmbeddings, OpenAIEmbeddings
from app.retrieval.search import SearchInput, retrieve
from app.schemas.documents import ExtractedPage, ExtractedTable


def page(number: int, content: str, *, tables=None) -> ExtractedPage:
    return ExtractedPage(
        page_number=number,
        original_text=content,
        normalized_text=content,
        method="native",
        warnings=[],
        tables=tables or [],
    )


def test_chunking_preserves_unicode_clauses_tables_and_versions():
    ident = uuid4()
    pages = [
        page(
            3,
            "ELIGIBILITY\n\nClause 3.2\nEligible bidders must submit ₹８０００.\n",
            tables=[ExtractedTable(rows=[["Item", "Quantity"], ["Pump", "2"]])],
        ),
        page(4, "The supporting certificate is mandatory.\n\n"),
    ]
    chunks = chunk_pages(ident, pages, 64, 15)
    assert chunks == chunk_pages(ident, reversed(pages), 64, 15)
    clause = next(item for item in chunks if "Eligible" in item.content)
    assert "₹８０００" in clause.content and "₹8000" in clause.normalized
    assert clause.section == "Clause 3.2"
    assert clause.page_start <= 3 <= clause.page_end
    table = next(item for item in chunks if item.kind == "table")
    assert "Pump | 2" in table.content
    assert table.page_start == table.page_end == 3
    assert {item.id for item in chunks}.isdisjoint(
        item.id for item in chunk_pages(uuid4(), pages, 64, 15)
    )
    assert all(item.tokens <= 64 for item in chunk_pages(ident, [page(1, "long " * 200)], 64, 15))


def test_chunking_omits_unreadable_pages_and_preserves_page_boundaries():
    pages = [
        page(1, "Submit a valid certificate."),
        page(2, "A scanned page with incidental native text.").model_copy(
            update={"method": "ocr_required"}
        ),
        page(3, "Text from a failed partial extraction.").model_copy(update={"method": "failed"}),
        page(4, "The final date is 18 April 2031."),
    ]
    chunks = chunk_pages(uuid4(), pages)
    assert [(chunk.page_start, chunk.page_end) for chunk in chunks] == [(1, 1), (4, 4)]
    assert [chunk.content for chunk in chunks] == [pages[0].original_text, pages[-1].original_text]


async def test_openai_provider_retries_validates_and_requires_opt_in(settings, monkeypatch):
    settings.rag_embedding_key = SecretStr("synthetic-test-key")
    settings.rag_dimensions = 3
    settings.rag_request_retries = 1
    transport = httpx.MockTransport(lambda _request: httpx.Response(500))
    with pytest.raises(EmbeddingError, match="external_embedding_disabled"):
        OpenAIEmbeddings(settings, transport)

    settings.rag_allow_external_private = True
    responses = iter(
        [
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(
                200,
                json={
                    "data": [
                        {"index": 1, "embedding": [0.0, 1.0, 0.0]},
                        {"index": 0, "embedding": [1.0, 0.0, 0.0]},
                    ]
                },
            ),
        ]
    )

    async def no_wait(_: float) -> None:
        return None

    monkeypatch.setattr("app.retrieval.provider.asyncio.sleep", no_wait)
    provider = OpenAIEmbeddings(settings, httpx.MockTransport(lambda _request: next(responses)))
    assert await provider.batch(["alpha", "beta"]) == [[1, 0, 0], [0, 1, 0]]
    malformed = httpx.MockTransport(
        lambda _request: httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0]}]})
    )
    with pytest.raises(EmbeddingError, match="invalid_embeddings"):
        await OpenAIEmbeddings(settings, malformed).one("alpha")
    limited = httpx.MockTransport(
        lambda _request: httpx.Response(429, headers={"Retry-After": "90"})
    )
    with pytest.raises(EmbeddingError, match="embedding_rate_limit") as error:
        await OpenAIEmbeddings(settings, limited).one("alpha")
    assert error.value.not_before > datetime.now(UTC) + timedelta(seconds=80)


async def version_for(session, document: UUID, pages: list[ExtractedPage], number: int = 1) -> UUID:
    version = DocumentVersion(
        document_id=document,
        version_number=number,
        sha256=str(number) * 64,
        storage_key="synthetic.pdf",
        original_filename="synthetic.pdf",
        mime_type="application/pdf",
        size_bytes=100,
        page_count=len(pages),
        status="completed",
        max_attempts=3,
    )
    session.add(version)
    await session.flush()
    session.add_all(DocumentPage(version_id=version.id, **item.model_dump()) for item in pages)
    return version.id


@pytest.mark.integration
async def test_offline_retrieval_evaluation_and_access(isolated_settings):
    config = isolated_settings.model_copy(
        update={
            "app_env": "development",
            "dev_catalog_enabled": True,
            "dev_catalog_token": SecretStr("a" * 64),
            "rag_enabled": True,
            "rag_provider": "mock",
            "rag_dimensions": 256,
            "rag_batch_size": 2,
            "rag_model": "offline-eval",
        }
    )
    engine = create_database_engine(config)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    provider = MockEmbeddings(config.rag_dimensions)
    try:
        async with sessions.begin() as session:
            tender = await synthetic(session)
            other = await synthetic(session)
            document = await session.scalar(
                select(TenderDocument.id).where(TenderDocument.tender_id == tender)
            )
            unrelated = await session.scalar(
                select(TenderDocument.id).where(TenderDocument.tender_id == other)
            )
            ident = await version_for(
                session,
                document,
                [
                    page(index, heading + "\n\n" + content)
                    for index, (heading, content, _) in enumerate(CASES, start=1)
                ],
            )
            foreign_version = await version_for(
                session, unrelated, [page(1, "UNRELATED\n\nEMD Pune payment")]
            )
            assert await enqueue(session, ident, config)
            assert await enqueue(session, ident, config) is None
            await enqueue(session, foreign_version, config)
        assert await process_index(sessions, config, provider)
        assert await process_index(sessions, config, provider)
        assert not await process_index(sessions, config, provider)
        async with sessions() as session:
            job = await session.scalar(select(IndexJob).where(IndexJob.version_id == ident))
            assert job.status == "ready" and job.chunk_count == job.embedded_count == 10
            for mode in ("keyword", "semantic", "hybrid"):
                found, reciprocal, correct, total = 0, 0.0, 0, 0
                started = monotonic()
                for expected, (_, _, query) in enumerate(CASES, start=1):
                    hits = await retrieve(
                        session,
                        config,
                        tender,
                        SearchInput(query=query, mode=mode, top_k=5),
                        provider,
                    )
                    pages = [hit.page_start for hit in hits]
                    found += int(expected in pages)
                    reciprocal += 1 / (pages.index(expected) + 1) if expected in pages else 0
                    for hit in hits:
                        total += 1
                        correct += int(
                            hit.tender_id == tender
                            and hit.document_id == document
                            and hit.version_id == ident
                            and CASES[hit.page_start - 1][1] in hit.content
                            and hit.source_ref.endswith(f"?page={hit.page_start}")
                        )
                    assert all(hit.version_id != foreign_version for hit in hits)
                print(
                    f"{mode}: recall@5={found / 10:.3f}, mrr@5={reciprocal / 10:.3f}, "
                    f"citations={correct}/{total}, ms={(monotonic() - started) * 1000:.2f}"
                )
                assert found >= 8 and correct == total
            hits = await retrieve(
                session,
                config,
                tender,
                SearchInput(
                    query="delivery Pune",
                    mode="keyword",
                    document_type="bid",
                    document_id=document,
                    section="DELIVERY",
                    page_from=8,
                    page_to=8,
                ),
            )
            assert len(hits) == 1 and hits[0].page_start == 8
            timings = await session.scalar(
                text("""
                EXPLAIN (ANALYZE, FORMAT JSON)
                SELECT chunk_id FROM chunk_embeddings
                JOIN document_chunks ON document_chunks.id = chunk_embeddings.chunk_id
                WHERE version_id = :version
                ORDER BY embedding <=> :vector LIMIT 5
            """).bindparams(bindparam("vector", type_=Vector())),
                {"version": ident, "vector": await provider.one("Delivery deadline")},
            )
            print(
                f"isolated fixture exact cosine plan: execution_ms={timings[0]['Execution Time']}"
            )
        async with sessions.begin() as session:
            await version_for(session, document, [page(1, "Revised without an index")], 2)
        async with sessions() as session:
            assert (
                await retrieve(session, config, tender, SearchInput(query="EMD", mode="keyword"))
                == []
            )
            prior = await retrieve(
                session, config, tender, SearchInput(query="EMD", mode="keyword", version_id=ident)
            )
            assert prior and prior[0].version_id == ident
        app = create_app(config)
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client,
        ):
            path = f"/api/v1/development/tenders/{tender}/documents/search"
            assert (await client.post(path, json={"query": "EMD"})).status_code == 401
            auth = {"Authorization": "Bearer " + "a" * 64}
            assert (
                await client.post(
                    path.replace("/development", ""), headers=auth, json={"query": "EMD"}
                )
            ).status_code == 404
            assert (
                await client.post(path, headers=auth, json={"query": "EMD", "top_k": 26})
            ).status_code == 422
            result = await client.post(
                path, headers=auth, json={"query": "EMD", "version_id": str(ident)}
            )
            assert result.status_code == 200 and result.json()
            assert result.headers["cache-control"] == "private, no-store"
            cross = await client.post(
                f"/api/v1/development/tenders/{tender}/documents/{unrelated}/{foreign_version}/index",
                headers=auth,
            )
            assert cross.status_code == 404
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test_jobs_resume_failed_batch_and_stale_lease(isolated_settings):
    config = isolated_settings.model_copy(
        update={
            "rag_enabled": True,
            "rag_provider": "mock",
            "rag_dimensions": 256,
            "rag_batch_size": 1,
            "rag_model": "retry-test",
        }
    )
    engine = create_database_engine(config)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    class FailSecondBatch(MockEmbeddings):
        async def batch(self, values):
            self.calls = getattr(self, "calls", 0) + 1
            if self.calls == 2:
                raise EmbeddingError("provider_busy", retryable=True)
            return await super().batch(values)

    try:
        async with sessions.begin() as session:
            tender = await synthetic(session)
            document = await session.scalar(
                select(TenderDocument.id).where(TenderDocument.tender_id == tender)
            )
            ident = await version_for(
                session,
                document,
                [page(1, "TURNOVER\n\nMinimum turnover"), page(2, "DELIVERY\n\nDelivery deadline")],
            )
            job_key = await enqueue(session, ident, config)
        assert await process_index(sessions, config, FailSecondBatch(config.rag_dimensions))
        async with sessions.begin() as session:
            job = await session.get(IndexJob, job_key)
            assert job.status == "queued" and job.embedded_count == 1
            job.status = "embedding"
            job.claim = uuid4()
            job.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        assert await process_index(sessions, config)
        async with sessions() as session:
            job = await session.get(IndexJob, job_key)
            assert job.status == "ready" and job.attempts == 2 and job.embedded_count == 2
    finally:
        await engine.dispose()
