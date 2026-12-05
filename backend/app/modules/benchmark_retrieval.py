"""Benchmark the protected retrieval SQL using an isolated local synthetic corpus."""

import argparse
import asyncio
import json
import math
import os
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderDocument, TenderSource
from app.db.session import create_database_engine, database_url
from app.retrieval.provider import MockEmbeddings, layout, profile
from app.retrieval.search import SearchInput, build_query, retrieve


def isolated(*, catalog: bool = False) -> Settings:
    configured = os.getenv("TEST_DATABASE_URL")
    if not configured:
        raise ValueError("TEST_DATABASE_URL must point to isolated loopback tenderpilot_test")
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(configured),
        rag_provider="mock",
        rag_dimensions=768 if catalog else 64,
    )
    url = database_url(settings)
    if url.database != "tenderpilot_test" or url.host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("Only an isolated loopback tenderpilot_test database is supported")
    return settings


async def seed(
    session: AsyncSession,
    cfg: Settings,
    source: str,
    count: int,
    provider: MockEmbeddings,
    *,
    catalog: bool = False,
) -> UUID:
    session.add(
        TenderSource(key=source, name="Synthetic benchmark", homepage="https://example.test/")
    )
    await session.flush()
    target = uuid4()
    vector = await provider.one("performance bank guarantee")
    encoded = "[" + ",".join(str(value) for value in vector) + "]"
    spread = [(f"catalog-{i}", uuid4(), count // 20) for i in range(20)]
    narrow = [("target", target, count // 10), ("other", uuid4(), count - count // 10)]
    for tag, ident, size in spread if catalog else narrow:
        now = datetime.now(UTC)
        session.add(
            Tender(
                id=ident,
                source_key=source,
                external_id=tag,
                reference_number=tag,
                title="Synthetic performance guarantee",
                official_url="https://example.test/",
                listing_url="https://example.test/",
                fingerprint="1" * 64,
                source_observed_at=now,
                last_synced_at=now,
                catalog_visible=catalog,
            )
        )
        await session.flush()
        doc = TenderDocument(
            tender_id=ident,
            title="Synthetic benchmark notice",
            url="https://example.test/",
            assistant_searchable=catalog,
        )
        session.add(doc)
        await session.flush()
        version = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            sha256="1" * 64,
            storage_key="synthetic.pdf",
            original_filename="synthetic.pdf",
            mime_type="application/pdf",
            status="completed",
            max_attempts=3,
            size_bytes=1,
        )
        session.add(version)
        await session.flush()
        session.add(
            IndexJob(
                version_id=version.id,
                layout=layout(cfg),
                profile=profile(cfg),
                status="ready",
                chunks_built=True,
                chunk_count=size,
                embedded_count=size,
            )
        )
        await session.execute(
            text("""
            INSERT INTO document_chunks
              (id, version_id, ordinal, section, page_start, page_end, kind, content,
               normalized, digest, tokens)
            SELECT gen_random_uuid(), :version, row, 'Guarantee', 1, 1, 'text',
                   'Performance bank guarantee clause ' || row,
                   'performance bank guarantee clause ' || row, md5(row::text), 7
            FROM generate_series(1, :size) AS rows(row)
        """),
            {"version": version.id, "size": size},
        )
        await session.execute(
            text("""
            INSERT INTO chunk_embeddings (chunk_id, profile, model, dimensions, embedding)
            SELECT id, :profile, :model, :dimensions, CAST(:vector AS vector)
            FROM document_chunks WHERE version_id = :version
        """),
            {
                "version": version.id,
                "profile": profile(cfg),
                "model": cfg.rag_model,
                "dimensions": cfg.rag_dimensions,
                "vector": encoded,
            },
        )
    return target


def percentiles(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    return {
        f"p{percent}": round(ordered[math.ceil(len(ordered) * percent / 100) - 1], 2)
        for percent in (50, 95, 99)
    }


async def measure(
    cfg: Settings, size: int, samples: int, concurrency: int, *, catalog: bool = False
) -> None:
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    source = "bench-" + uuid4().hex[:12]
    mock = MockEmbeddings(cfg.rag_dimensions)
    sem = asyncio.Semaphore(concurrency)
    try:
        async with sessions.begin() as session:
            tender = await seed(session, cfg, source, size, mock, catalog=catalog)
        scope = None if catalog else tender
        for mode in ("keyword", "semantic", "hybrid"):
            options = SearchInput(query="performance bank guarantee", mode=mode, top_k=5)

            async def query(options: SearchInput) -> float:
                async with sem, sessions() as session:
                    started = perf_counter()
                    hits = await retrieve(session, cfg, scope, options, mock, catalog=catalog)
                    assert len(hits) == 5 and (
                        catalog or all(hit.tender_id == tender for hit in hits)
                    )
                    return 1000 * (perf_counter() - started)

            await query(options)
            durations = await asyncio.gather(*(query(options) for _ in range(samples)))
            vector = None if mode == "keyword" else await mock.one(options.query)
            statement, parameters = build_query(
                cfg, scope, options, vector, explain=True, catalog=catalog
            )
            async with sessions() as session:
                plan = (await session.execute(statement, parameters)).scalar_one()[0]
            print(
                json.dumps(
                    {
                        "chunks": size,
                        "tender_chunks": size // 20 if catalog else size // 10,
                        "scope": "catalog" if catalog else "tender",
                        "mode": mode,
                        "samples": samples,
                        "concurrency": concurrency,
                        "request_ms": percentiles(durations),
                        "execution_ms": plan["Execution Time"],
                        "plan": plan["Plan"],
                    },
                    default=str,
                ),
                flush=True,
            )
    finally:
        try:
            async with sessions.begin() as session:
                await session.execute(delete(Tender).where(Tender.source_key == source))
                await session.execute(delete(TenderSource).where(TenderSource.key == source))
        finally:
            await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--chunks", type=int, choices=(1000, 10000, 100000), nargs="+", default=[1000]
    )
    parser.add_argument("--samples", type=int, choices=range(10, 101), default=30, metavar="10–100")
    parser.add_argument("--concurrency", type=int, choices=(1, 2, 4, 8), default=1)
    parser.add_argument("--catalog", action="store_true")
    args = parser.parse_args()
    cfg = isolated(catalog=args.catalog)
    for size in args.chunks:
        asyncio.run(measure(cfg, size, args.samples, args.concurrency, catalog=args.catalog))


if __name__ == "__main__":
    main()
