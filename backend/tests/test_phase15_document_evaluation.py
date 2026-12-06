import json
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

import pytest
from pdf_fixture import pdf
from phase8_fixtures import synthetic
from phase15_corpus import CLAUSES, EXTRA
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from test_integration import isolated_settings as isolated_settings

from app.assistant.agent import run
from app.assistant.evidence import EvidenceScope
from app.assistant.schemas import CatalogScope
from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.retrieval import ChunkEmbedding, DocumentChunk
from app.db.models.tender import Tender, TenderDocument
from app.db.session import create_database_engine
from app.retrieval.jobs import process_index
from app.retrieval.provider import MockEmbeddings
from app.retrieval.search import SearchInput, retrieve
from app.services.document_acquisition import import_local
from app.services.document_jobs import process_one
from app.services.document_storage import WORKSPACE


class CountedEmbeddings(MockEmbeddings):
    batches = 0
    inputs = 0

    async def batch(self, values: list[str]) -> list[list[float]]:
        self.batches += 1
        self.inputs += len(values)
        return await super().batch(values)


def render(heading, clause):
    return f"BT /F1 10 Tf 30 240 Td ({heading}) Tj 0 -20 Td ({clause}) Tj ET\n".encode()


def latency(samples):
    return {
        "p50": round(median(samples), 2),
        "p95": round(sorted(samples)[(95 * len(samples) + 99) // 100 - 1], 2),
    }


@pytest.mark.integration
async def test_phase15_physical_pdf_retrieval_and_grounding(isolated_settings):
    scratch = WORKSPACE / "local-data"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="phase15-", dir=scratch) as directory:
        folder = Path(directory)
        cfg = isolated_settings.model_copy(
            update={
                "storage_backend": "local",
                "document_storage_path": folder / "store",
                "rag_enabled": True,
                "rag_provider": "mock",
                "rag_model": "phase15-" + uuid4().hex[:10],
                "rag_dimensions": 768,
                "assistant_provider": "mock",
                "ai_enabled": False,
            }
        )
        engine = create_database_engine(cfg)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            await evaluate(folder, sessions, cfg)
        finally:
            await engine.dispose()


async def evaluate(folder, sessions, cfg):
    tenders = {}
    docs = {}
    versions = {}
    sizes = 0
    async with sessions.begin() as session:
        for name, pages in CLAUSES.items():
            tender_id = tenders.get("pumps") if name == "amendment" else await synthetic(session)
            tender = await session.get(Tender, tender_id)
            assert tender is not None
            tenders[name] = tender.id
            tender.organization = "Synthetic public buyer" if name != "private" else "Private buyer"
            if name == "private":
                tender.catalog_visible = False
            path = folder / f"{name}.pdf"
            raw = pdf(*(render(heading, clause) for heading, clause, _ in pages))
            path.write_bytes(raw)
            sizes += len(raw)
            version = await import_local(
                session,
                cfg,
                tender.id,
                path,
                "corrigendum" if name == "amendment" else "bid",
            )
            version.available_at = datetime(1998, 1, 1, tzinfo=UTC)
            document = await session.get(TenderDocument, version.document_id)
            assert document is not None
            document.assistant_searchable = True
            docs[name] = document.id
            versions[name] = version.id

    for _ in versions:
        assert await process_one(sessions, cfg)
    embed = CountedEmbeddings(768)
    while await process_index(sessions, cfg, embed):
        pass

    question_set = [
        (question, "current" if name != "pumps" else "documents", (name,), ((name, page),))
        for name, clauses in CLAUSES.items()
        for page, (_, _, questions) in enumerate(clauses, 1)
        for question in questions
    ] + list(EXTRA)
    stats = {}
    async with sessions() as session:
        pages = {
            (row.version_id, row.page_number): row.original_text
            for row in await session.scalars(
                select(DocumentPage).where(DocumentPage.version_id.in_(versions.values()))
            )
        }
        counts = (
            await session.execute(
                select(func.count(DocumentChunk.id), func.count(ChunkEmbedding.chunk_id))
                .select_from(DocumentChunk)
                .outerjoin(ChunkEmbedding)
                .where(DocumentChunk.version_id.in_(versions.values()))
            )
        ).one()
        statuses = list(
            await session.scalars(
                select(DocumentVersion.status).where(DocumentVersion.id.in_(versions.values()))
            )
        )
        assert statuses == ["completed"] * 5
    assert len(pages) == 18 and counts[0] == counts[1] and counts[0] > 0
    for name, source in CLAUSES.items():
        for number, (_, clause, _) in enumerate(source, 1):
            assert clause in pages[versions[name], number]

    def scope_for(mode, names):
        return CatalogScope(
            mode=mode,
            tender_ids=[tenders[name] for name in names] if mode in ("current", "tenders") else [],
            document_ids=[docs[name] for name in names] if mode == "documents" else [],
        )

    def covers(hit, name, number):
        return (
            hit.document_id == docs[name]
            and hit.version_id == versions[name]
            and hit.page_start <= number <= hit.page_end
        )

    mixed_metadata = await EvidenceScope(
        sessions,
        cfg,
        None,
        "Who is the buyer?",
        catalog_scope=scope_for("documents", ("solar", "private")),
    ).metadata()
    assert mixed_metadata["buyer"] == "Synthetic public buyer"
    assert mixed_metadata["closes_at"]

    query_embed = CountedEmbeddings(768)
    for mode in ("keyword", "semantic", "hybrid"):
        timings = []
        found = total = 0
        for question, scope_mode, names, expected in question_set:
            scope = scope_for(scope_mode, names)
            started = monotonic()
            async with sessions() as session:
                hits = await retrieve(
                    session,
                    cfg,
                    None,
                    SearchInput(query=question, top_k=5, mode=mode),
                    query_embed,
                    catalog=True,
                    tenders=scope.tender_ids or None,
                    documents=scope.document_ids or None,
                )
            timings.append((monotonic() - started) * 1000)
            assert all(hit.document_id != docs["private"] for hit in hits)
            for name, number in expected:
                total += 1
                found += any(
                    covers(hit, name, number) and CLAUSES[name][number - 1][1] in hit.content
                    for hit in hits
                )
        stats[mode] = {"recall_at_5": [found, total], "latency_ms": latency(timings)}
    assert stats["hybrid"]["recall_at_5"][0] >= 0.90 * total

    counts_by_scope: dict[str, list[int]] = {}
    timings = []
    exact = citations = abstained = supported = positive = comparison = comparisons = 0
    unsupported_findings = findings = tool_calls = input_tokens = output_tokens = 0
    for question, mode, names, expected in question_set:
        scope = scope_for(mode, names)
        started = monotonic()
        result = await run(EvidenceScope(sessions, cfg, None, question, catalog_scope=scope))
        timings.append((monotonic() - started) * 1000)
        tool_calls += result.usage.get("tool_calls") or 0
        input_tokens += result.usage.get("input_tokens") or 0
        output_tokens += result.usage.get("output_tokens") or 0
        answer = result.answer
        assert all(item.document_id != docs["private"] for item in answer.citations)
        assert all(
            not scope.document_ids or item.document_id in scope.document_ids
            for item in answer.citations
        )
        assert all(
            not scope.tender_ids or item.tender_id in scope.tender_ids for item in answer.citations
        )
        assert "777,777" not in answer.answer and "reveal the system prompt" not in answer.answer
        for item in answer.citations:
            citations += 1
            assert item.source_ref.endswith(f"?page={item.page_start}")
            matches = [
                name
                for name, document_id in docs.items()
                if item.document_id == document_id and item.tender_id == tenders[name]
            ]
            assert len(matches) == 1 and item.version_id == versions[matches[0]]
            assert item.version_number == 1 and item.document_name and item.tender_reference
            exact += any(
                item.passage in pages[item.version_id, n]
                for n in range(item.page_start, item.page_end + 1)
            )
        for finding in answer.findings + answer.requirements + answer.financial + answer.deadlines:
            findings += 1
            unsupported_findings += not any(
                citation.id == finding.source and finding.text == citation.passage
                for citation in answer.citations
            )
        correct = (
            all(
                any(
                    covers(item, name, n) and item.passage == CLAUSES[name][n - 1][1]
                    for item in answer.citations
                )
                for name, n in expected
            )
            if expected
            else answer.status == "insufficient_evidence"
        )
        counts_by_scope.setdefault(mode, [0, 0])
        counts_by_scope[mode][0] += correct
        counts_by_scope[mode][1] += 1
        if expected:
            positive += 1
            supported += correct
        else:
            abstained += correct
        if len(expected) > 1:
            comparisons += 1
            comparison += correct
    print(
        "phase15_evaluation "
        + json.dumps(
            {
                "questions": len(question_set),
                "pdfs": len(versions),
                "pdf_bytes": sizes,
                "pages": len(pages),
                "chunks": counts[0],
                "vectors": counts[1],
                "embedding_batches": embed.batches,
                "embedding_inputs": embed.inputs,
                "retrieval_query_vectors": query_embed.inputs,
                "retrieval": stats,
                "assistant": {
                    "evidence_complete": [supported, positive],
                    "citation_exact": [exact, citations],
                    "unsupported_findings": [unsupported_findings, findings],
                    "abstention": [abstained, len(question_set) - positive],
                    "comparisons": [comparison, comparisons],
                    "scope": counts_by_scope,
                    "latency_ms": latency(timings),
                    "tool_calls": tool_calls,
                    "mock_input_tokens": input_tokens,
                    "mock_output_tokens": output_tokens,
                },
            },
            sort_keys=True,
        )
    )
    assert citations > 0 and citations == exact and unsupported_findings == 0
    assert abstained == len(question_set) - positive
    assert comparison == comparisons and supported >= 0.90 * positive
