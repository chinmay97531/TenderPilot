"""Bulk GeM listing ingest, PDF acquisition, extraction, and embedding.

Raises runtime budgets in-process. Target: >=1000 stored GeM documents with
completed extraction and ready index/embeddings.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.core.config import Settings
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import GemConnector
from app.retrieval.jobs import process_index
from app.services import gem_documents
from app.services.document_jobs import process_one
from app.services.gem_budget import Batch, GeMProgress, reserve, window_number
from app.services.gem_ingestion import GemRunOptions, run_gem

TARGET = 1000


async def counts(engine: AsyncEngine) -> dict[str, int]:
    async with engine.connect() as conn:
        tenders = (
            await conn.execute(text("select count(*) from tenders where source_key='gem'"))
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
        failed = (
            await conn.execute(
                text(
                    """
                    select count(*) from document_acquisitions da
                    join tender_documents td on td.id=da.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem' and da.status='failed'
                    """
                )
            )
        ).scalar_one()
        versions = (
            await conn.execute(
                text(
                    """
                    select count(*) from document_versions dv
                    join tender_documents td on td.id=dv.document_id
                    join tenders t on t.id=td.tender_id
                    where t.source_key='gem' and dv.status='completed'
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
        "tenders": tenders,
        "docs": docs,
        "stored": stored,
        "queued": queued,
        "failed": failed,
        "versions": versions,
        "indexed": indexed,
        "embeddings": embeddings,
    }


async def reset_budget(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text("select coordination from document_acquisition_state where source_key='gem'")
            )
        ).scalar_one_or_none()
        progress = GeMProgress.model_validate(row or {})
        progress.day = datetime.now(UTC).date().isoformat()
        progress.daily_requests = 0
        progress.batch = Batch(window=window_number(datetime.now(UTC)))
        progress.serverless_lease_owner = None
        progress.serverless_lease_until = None
        progress.last_request = None
        await conn.execute(
            text(
                """
                insert into document_acquisition_state
                  (source_key, coordination, download_requests, stored_payloads)
                values ('gem', CAST(:c AS jsonb), 0, 0)
                on conflict (source_key) do update set
                  coordination=EXCLUDED.coordination,
                  pause_code=null,
                  next_request_at=null
                """
            ),
            {"c": progress.model_dump_json()},
        )


async def prepare_documents(engine: AsyncEngine) -> None:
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
                update tender_documents td
                set processing_status='linked'
                from tenders t
                where t.id=td.tender_id and t.source_key='gem'
                  and td.url ~ '^https://bidplus\\.gem\\.gov\\.in/(showbidDocument|showradocumentPdf)/[0-9]+$'
                  and td.processing_status <> 'linked'
                """
            )
        )
        inserted = await conn.execute(
            text(
                """
                insert into document_acquisitions
                  (document_id, status, attempts, requested_at, available_at)
                select td.id, 'queued', 0, now(), now()
                from tender_documents td
                join tenders t on t.id=td.tender_id
                where t.source_key='gem'
                  and td.processing_status='linked'
                  and not exists (
                    select 1 from document_acquisitions da where da.document_id=td.id
                  )
                  and not exists (
                    select 1 from document_versions dv where dv.document_id=td.id
                  )
                returning document_id
                """
            )
        )
        requeued = await conn.execute(
            text(
                """
                update document_acquisitions da
                set status='queued', attempts=0, error_code=null, available_at=now(),
                    claim=null, lease_until=null
                from tender_documents td
                join tenders t on t.id=td.tender_id
                where da.document_id=td.id and t.source_key='gem'
                  and da.status in ('failed','fetching')
                returning da.document_id
                """
            )
        )
        print(
            "enqueued",
            len(inserted.mappings().all()),
            "requeued",
            len(requeued.mappings().all()),
            flush=True,
        )


async def ingest_listings(settings: Settings, start_page: int) -> int:
    options = GemRunOptions(
        max_pages=10,
        start_page=start_page,
        max_records=100,
        request_delay=2.0,
        dry_run=False,
        stream="bulk-competition",
    )
    engine = create_database_engine(settings)
    connector = GemConnector(
        authorized=True,
        settings=settings,
        request_delay=2.0,
        timeout=30,
    )

    async def reserve_request() -> None:
        await reserve(engine, settings)

    connector.reserve_request = reserve_request
    try:
        report = await run_gem(settings, connector, options)
    finally:
        await engine.dispose()
    print(
        "ingest",
        {
            "status": report.status,
            "error": report.error,
            "pages": report.pages_fetched,
            "records": report.records_fetched,
            "inserted": report.inserted,
            "updated": report.updated,
            "next_page": report.next_page,
            "last_page": report.last_successful_page,
        },
        flush=True,
    )
    return report.next_page or ((report.last_successful_page or start_page) + 1)


async def main() -> None:
    settings = Settings().model_copy(
        update={
            "gem_document_batch_size": 5,
            "gem_document_request_delay_seconds": 2,
            "gem_approved_request_delay_seconds": 2,
            "gem_approved_documents_per_batch": 1000,
            "gem_approved_requests_per_day": 5000,
            "gem_max_documents_per_batch": 1000,
        }
    )
    print(
        "limits",
        settings.gem_document_limit,
        settings.gem_approved_requests_per_day,
        settings.embedding_available,
        flush=True,
    )
    print("creating engine", flush=True)
    engine = create_database_engine(settings)
    print("resetting budget", flush=True)
    await reset_budget(engine)
    print("start", await counts(engine), flush=True)

    page = 1
    for i in range(20):
        current = await counts(engine)
        if current["docs"] >= TARGET + 50:
            break
        print(f"listing round {i + 1} from page {page}", flush=True)
        try:
            page = await ingest_listings(settings, page)
        except Exception as exc:  # noqa: BLE001 - keep bulk job moving
            print("listing error", type(exc).__name__, exc, flush=True)
            await asyncio.sleep(5)
            continue
        await prepare_documents(engine)
        print("after listing", await counts(engine), flush=True)

    await prepare_documents(engine)
    await reset_budget(engine)

    sessions = async_sessionmaker(engine, expire_on_commit=False)
    for i in range(300):
        current = await counts(engine)
        print(f"download round {i + 1}", current, flush=True)
        if current["stored"] >= TARGET:
            break
        if current["queued"] == 0:
            await prepare_documents(engine)
            current = await counts(engine)
            if current["queued"] == 0 and current["docs"] < TARGET:
                try:
                    page = await ingest_listings(settings, page)
                    await prepare_documents(engine)
                except Exception as exc:  # noqa: BLE001
                    print("listing refill error", type(exc).__name__, exc, flush=True)
            current = await counts(engine)
            if current["queued"] == 0:
                print("no queued docs; stopping download phase", flush=True)
                break
        async with engine.begin() as conn:
            row = (
                await conn.execute(
                    text(
                        "select coordination from document_acquisition_state where source_key='gem'"
                    )
                )
            ).scalar_one()
            progress = GeMProgress.model_validate(row or {})
            if len(progress.batch.documents) >= settings.gem_approved_documents_per_batch:
                progress.batch = Batch(window=window_number(datetime.now(UTC)))
            progress.serverless_lease_owner = None
            progress.serverless_lease_until = None
            await conn.execute(
                text(
                    """
                    update document_acquisition_state
                    set coordination=CAST(:c AS jsonb), pause_code=null, next_request_at=null
                    where source_key='gem'
                    """
                ),
                {"c": progress.model_dump_json()},
            )
        acquired = await gem_documents.run_batch(engine, settings, scheduled=True)
        print(f"  acquired {acquired}", flush=True)
        if acquired == 0:
            await asyncio.sleep(2)

    for i in range(3000):
        if not await process_one(sessions, settings):
            break
        if i % 25 == 0:
            print(f"extract progress {i + 1}", await counts(engine), flush=True)
    print("after extract", await counts(engine), flush=True)

    for i in range(3000):
        if not await process_index(sessions, settings):
            break
        if i % 25 == 0:
            print(f"index progress {i + 1}", await counts(engine), flush=True)

    print("FINAL", await counts(engine), flush=True)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
