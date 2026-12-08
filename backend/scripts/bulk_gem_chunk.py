"""Run one bounded chunk of GeM bulk ingest/download/extract/index."""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import app.db.models.document  # noqa: F401
import app.db.models.retrieval  # noqa: F401
import app.db.models.tender  # noqa: F401
from app.core.config import Settings
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GemConnector
from app.retrieval.jobs import process_index
from app.services import gem_documents
from app.services.document_jobs import process_one
from app.services.gem_budget import Batch, GeMProgress, reserve, window_number
from app.services.gem_ingestion import GemRunOptions, run_gem


def settings() -> Settings:
    return Settings().model_copy(
        update={
            "gem_document_batch_size": 5,
            "gem_document_request_delay_seconds": 1,
            "gem_approved_request_delay_seconds": 1,
            "gem_approved_documents_per_batch": 1000,
            "gem_approved_requests_per_day": 5000,
            "gem_max_documents_per_batch": 1000,
            # Competition bulk run: avoid the default 24h pause, but wait long enough
            # that a hard Google daily/project 429 does not spin the worker.
            "gemini_quota_pause_seconds": 900,
            "gemini_requests_per_minute": 10,
        }
    )


async def counts(engine):
    async with engine.connect() as conn:
        stored = (
            await conn.execute(
                text(
                    """
                    select count(*) from document_acquisitions da
                    join tender_documents td on td.id=da.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem' and da.status='stored'
                    """
                )
            )
        ).scalar_one()
        docs = (
            await conn.execute(
                text(
                    """
                    select count(*) from tender_documents td
                    join tenders t on t.id=td.tender_id where t.source_key='gem'
                    """
                )
            )
        ).scalar_one()
        queued = (
            await conn.execute(
                text(
                    """
                    select count(*) from document_acquisitions da
                    join tender_documents td on td.id=da.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem' and da.status in ('queued','fetching')
                    """
                )
            )
        ).scalar_one()
        indexed = (
            await conn.execute(
                text(
                    """
                    select count(*) from document_index_jobs j
                    join document_versions dv on dv.id=j.version_id
                    join tender_documents td on td.id=dv.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem' and j.status='ready'
                    """
                )
            )
        ).scalar_one()
        embeddings = (
            await conn.execute(
                text(
                    """
                    select count(*) from chunk_embeddings e
                    join document_chunks c on c.id=e.chunk_id
                    join document_versions dv on dv.id=c.version_id
                    join tender_documents td on td.id=dv.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem'
                    """
                )
            )
        ).scalar_one()
    return {
        "docs": docs,
        "stored": stored,
        "queued": queued,
        "indexed": indexed,
        "embeddings": embeddings,
    }


async def prepare(engine) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                update tender_documents td
                set url = replace(td.url, '/showbidDocument/', '/showradocumentPdf/')
                from tenders t
                where t.id=td.tender_id and t.source_key='gem'
                  and t.reference_number like '%/R/%'
                  and td.url like '%/showbidDocument/%'
                """
            )
        )
        await conn.execute(
            text(
                """
                update tender_documents td set processing_status='linked'
                from tenders t
                where t.id=td.tender_id and t.source_key='gem'
                  and td.url ~ '^https://bidplus\\.gem\\.gov\\.in/(showbidDocument|showradocumentPdf)/[0-9]+$'
                """
            )
        )
        await conn.execute(
            text(
                """
                insert into document_acquisitions
                  (document_id, status, attempts, requested_at, available_at)
                select td.id, 'queued', 0, now(), now()
                from tender_documents td
                join tenders t on t.id=td.tender_id
                where t.source_key='gem' and td.processing_status='linked'
                  and not exists (select 1 from document_acquisitions da where da.document_id=td.id)
                  and not exists (select 1 from document_versions dv where dv.document_id=td.id)
                on conflict do nothing
                """
            )
        )
        await conn.execute(
            text(
                """
                update document_acquisitions da
                set status='queued', attempts=0, error_code=null, available_at=now(),
                    claim=null, lease_until=null
                from tender_documents td join tenders t on t.id=td.tender_id
                where da.document_id=td.id and t.source_key='gem'
                  and da.status in ('failed','fetching')
                """
            )
        )


async def reset_budget(engine) -> None:
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text("select coordination from document_acquisition_state where source_key='gem'")
            )
        ).scalar_one_or_none()
        progress = GeMProgress.model_validate(row or {})
        progress.day = datetime.now(UTC).date().isoformat()
        # Keep daily counter; only clear lease/window pressure.
        progress.batch = Batch(window=window_number(datetime.now(UTC)))
        progress.serverless_lease_owner = None
        progress.serverless_lease_until = None
        progress.last_request = None
        await conn.execute(
            text(
                """
                insert into document_acquisition_state (source_key, coordination)
                values ('gem', CAST(:c AS jsonb))
                on conflict (source_key) do update
                set coordination=EXCLUDED.coordination, pause_code=null, next_request_at=null
                """
            ),
            {"c": progress.model_dump_json()},
        )


async def ingest(cfg: Settings, start_page: int, pages: int) -> int:
    engine = create_database_engine(cfg)
    connector = GemConnector(authorized=True, settings=cfg, request_delay=1.0, timeout=30)

    async def reserve_request() -> None:
        await reserve(engine, cfg)

    connector.reserve_request = reserve_request
    try:
        report = await run_gem(
            cfg,
            connector,
            GemRunOptions(
                max_pages=pages,
                start_page=start_page,
                max_records=min(100, pages * 10),
                request_delay=1.0,
                stream="bulk-competition",
            ),
        )
    finally:
        await engine.dispose()
    print(
        {
            "ingest_status": report.status,
            "error": report.error,
            "pages": report.pages_fetched,
            "inserted": report.inserted,
            "updated": report.updated,
            "next_page": report.next_page,
        },
        flush=True,
    )
    return report.next_page or (start_page + pages)


async def download(cfg: Settings, engine, rounds: int) -> int:
    total = 0
    for _ in range(rounds):
        await reset_budget(engine)
        n = await gem_documents.run_batch(engine, cfg, scheduled=True)
        total += n
        print({"acquired": n}, flush=True)
        if n == 0:
            break
    return total


async def release_rate_limited(engine) -> int:
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                """
                update document_index_jobs j
                set available_at=now(), error_code=null, status='queued',
                    claim=null, lease_until=null
                from document_versions dv
                join tender_documents td on td.id=dv.document_id
                join tenders t on t.id=td.tender_id
                where j.version_id=dv.id and t.source_key='gem'
                  and j.status='queued'
                  and (
                    j.error_code='embedding_rate_limit'
                    or j.available_at > now()
                  )
                """
            )
        )
    return result.rowcount or 0


async def gemini_pause_ttl(cfg: Settings) -> int:
    from hashlib import sha256

    from app.core.cache import create_cache

    key = cfg.gemini_api_key
    if key is None:
        return 0
    fingerprint = sha256(key.get_secret_value().encode()).hexdigest()[:20]
    pause = f"tenderpilot:gemini:{{{fingerprint}}}:quota"
    cache = create_cache(cfg)
    try:
        ttl = await cache.ttl(pause)
        return max(0, int(ttl or 0))
    finally:
        await cache.aclose()


async def extract_index(cfg: Settings, engine, limit: int) -> tuple[int, int]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    extracted = indexed = 0
    for _ in range(limit):
        if not await process_one(sessions, cfg):
            break
        extracted += 1
    released = await release_rate_limited(engine)
    if released:
        print({"released_index_jobs": released}, flush=True)
    for _ in range(limit):
        pause_for = await gemini_pause_ttl(cfg)
        if pause_for > 0:
            wait = min(pause_for + 1, cfg.gemini_quota_pause_seconds)
            print({"waiting_gemini_pause_seconds": wait}, flush=True)
            await asyncio.sleep(wait)
        if not await process_index(sessions, cfg):
            break
        indexed += 1
        # Pace Gemini embedding calls to reduce immediate re-rate-limits.
        await asyncio.sleep(2.0)
    return extracted, indexed


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-page", type=int, default=1)
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--download-rounds", type=int, default=8)
    parser.add_argument("--process-limit", type=int, default=80)
    parser.add_argument("--skip-ingest", action="store_true")
    args = parser.parse_args()

    cfg = settings()
    engine = create_database_engine(cfg)
    print("before", await counts(engine), flush=True)
    next_page = args.start_page
    if not args.skip_ingest:
        next_page = await ingest(cfg, args.start_page, args.pages)
        await prepare(engine)
    else:
        await prepare(engine)
    acquired = await download(cfg, engine, args.download_rounds)
    extracted, indexed = await extract_index(cfg, engine, args.process_limit)
    print(
        {
            "next_page": next_page,
            "acquired": acquired,
            "extracted": extracted,
            "indexed": indexed,
            "after": await counts(engine),
        },
        flush=True,
    )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
