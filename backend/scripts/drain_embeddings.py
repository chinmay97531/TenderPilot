"""Drain pending GeM document index/embedding jobs.

Honors Gemini free-tier daily quota pauses, then processes until the backlog is gone.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

import app.db.models.document  # noqa: F401
import app.db.models.retrieval  # noqa: F401
import app.db.models.tender  # noqa: F401
from app.ai.gemini_quota import parse_gemini_retry_seconds, quota_key_prefix
from app.core.cache import create_cache
from app.core.config import Settings
from app.db.session import create_database_engine
from app.retrieval.jobs import process_index
from app.retrieval.provider import EmbeddingError
from app.services.document_jobs import process_one

LOG = "[drain-embeddings]"


def settings() -> Settings:
    return Settings().model_copy(
        update={
            "gemini_quota_pause_seconds": 86400,
            "gemini_requests_per_minute": 10,
            "rag_batch_size": 16,
        }
    )


async def counts(engine) -> dict[str, int]:
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    text(
                        """
                    select
                      (select count(*) from document_versions where status='completed') as ver_ok,
                      (select count(*) from document_index_jobs j
                         join document_versions dv on dv.id=j.version_id
                         join tender_documents td on td.id=dv.document_id
                         join tenders t on t.id=td.tender_id
                         where t.source_key='gem' and j.status='ready') as indexed,
                      (select count(*) from document_index_jobs j
                         join document_versions dv on dv.id=j.version_id
                         join tender_documents td on td.id=dv.document_id
                         join tenders t on t.id=td.tender_id
                         where t.source_key='gem' and j.status<>'ready') as pending,
                      (select count(*) from chunk_embeddings e
                         join document_chunks c on c.id=e.chunk_id
                         join document_versions dv on dv.id=c.version_id
                         join tender_documents td on td.id=dv.document_id
                         join tenders t on t.id=td.tender_id
                         where t.source_key='gem') as embeddings
                    """
                    )
                )
            )
            .mappings()
            .one()
        )
        return dict(row)


async def release_jobs(engine) -> int:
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
                  and j.status in ('queued', 'failed', 'chunking', 'embedding')
                """
            )
        )
    return result.rowcount or 0


async def pause_ttl(cfg: Settings) -> int:
    key = cfg.gemini_api_key
    if key is None:
        return 0
    pause = quota_key_prefix(key) + ":quota"
    cache = create_cache(cfg)
    try:
        return max(0, int(await cache.ttl(pause) or 0))
    finally:
        await cache.aclose()


async def set_pause(cfg: Settings, seconds: int) -> None:
    key = cfg.gemini_api_key
    assert key is not None
    pause = quota_key_prefix(key) + ":quota"
    cache = create_cache(cfg)
    try:
        await cache.set(pause, "1", ex=max(60, min(seconds, 86400)))
    finally:
        await cache.aclose()


async def probe_quota(cfg: Settings) -> tuple[bool, int]:
    """Return (ok, retry_seconds)."""
    import httpx

    key = cfg.gemini_api_key
    assert key is not None
    model = f"models/{cfg.rag_model}"
    url = f"https://generativelanguage.googleapis.com/v1beta/{model}:batchEmbedContents"
    payload = {
        "requests": [
            {
                "model": model,
                "content": {"parts": [{"text": "drain quota probe"}]},
                "taskType": "RETRIEVAL_DOCUMENT",
                "outputDimensionality": cfg.rag_dimensions,
            }
        ]
    }
    async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
        response = await client.post(
            url,
            headers={"x-goog-api-key": key.get_secret_value()},
            json=payload,
        )
    if response.is_success:
        return True, 0
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = None
    return False, parse_gemini_retry_seconds(body, cfg.gemini_quota_pause_seconds)


async def wait_for_quota(cfg: Settings) -> None:
    while True:
        ttl = await pause_ttl(cfg)
        # Re-probe periodically even while a pause key exists; free-tier windows
        # and RetryInfo can be optimistic, and a live 200 should resume early.
        ok, retry = await probe_quota(cfg)
        if ok:
            pause = quota_key_prefix(cfg.gemini_api_key) + ":quota"  # type: ignore[union-attr]
            cache = create_cache(cfg)
            try:
                await cache.delete(pause)
            finally:
                await cache.aclose()
            print(LOG, "quota_open", flush=True)
            return
        print(LOG, "quota_still_closed", retry, flush=True)
        await set_pause(cfg, retry)
        ttl = max(ttl, retry)
        wait = min(max(ttl, 60), 900)
        print(
            LOG,
            "waiting_for_quota",
            {"ttl": ttl, "sleep": wait, "until": datetime.now(UTC).isoformat()},
            flush=True,
        )
        await asyncio.sleep(wait)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract-limit", type=int, default=50)
    parser.add_argument("--index-batch", type=int, default=25)
    parser.add_argument("--max-rounds", type=int, default=500)
    args = parser.parse_args()

    cfg = settings()
    engine = create_database_engine(cfg)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    print(LOG, "start", await counts(engine), flush=True)

    # Finish extraction while embeddings may still be paused.
    for _ in range(args.extract_limit):
        if not await process_one(sessions, cfg):
            break

    ok, retry = await probe_quota(cfg)
    if not ok:
        await set_pause(cfg, retry)
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    update document_index_jobs j
                    set available_at=now() + make_interval(secs => :secs),
                        error_code='embedding_rate_limit',
                        status='queued',
                        claim=null,
                        lease_until=null
                    from document_versions dv
                    join tender_documents td on td.id=dv.document_id
                    join tenders t on t.id=td.tender_id
                    where j.version_id=dv.id and t.source_key='gem'
                      and j.status<>'ready'
                    """
                ),
                {"secs": retry},
            )
        print(LOG, "scheduled_after_quota_reset", retry, flush=True)
        await wait_for_quota(cfg)

    for round_no in range(1, args.max_rounds + 1):
        current = await counts(engine)
        print(LOG, f"round={round_no}", current, flush=True)
        if current["pending"] == 0 and current["indexed"] > 0:
            # Keep extracting any remaining stored docs into index jobs.
            extracted = 0
            for _ in range(20):
                if not await process_one(sessions, cfg):
                    break
                extracted += 1
            current = await counts(engine)
            if current["pending"] == 0:
                print(LOG, "DONE", current, flush=True)
                await engine.dispose()
                return 0

        ttl = await pause_ttl(cfg)
        if ttl > 0:
            await wait_for_quota(cfg)

        released = await release_jobs(engine)
        if released:
            print(LOG, "released", released, flush=True)

        for _ in range(10):
            if not await process_one(sessions, cfg):
                break

        indexed = 0
        for _ in range(args.index_batch):
            ttl = await pause_ttl(cfg)
            if ttl > 0:
                print(LOG, "hit_pause_mid_batch", ttl, flush=True)
                break
            try:
                if not await process_index(sessions, cfg):
                    break
            except EmbeddingError as exc:
                retry = 60
                if exc.not_before is not None:
                    retry = max(
                        60,
                        int((exc.not_before - datetime.now(UTC)).total_seconds()),
                    )
                elif exc.code == "embedding_rate_limit":
                    ok, retry = await probe_quota(cfg)
                    if ok:
                        retry = 60
                await set_pause(cfg, retry)
                print(LOG, "embedding_error", exc.code, retry, flush=True)
                break
            except Exception as exc:  # noqa: BLE001 - keep drain alive across transient failures
                print(LOG, "index_exception", type(exc).__name__, str(exc)[:200], flush=True)
                ok, retry = await probe_quota(cfg)
                if not ok:
                    await set_pause(cfg, retry)
                    print(LOG, "pausing_after_exception", retry, flush=True)
                break
            indexed += 1
            await asyncio.sleep(2)
        print(LOG, "indexed_this_round", indexed, flush=True)
        if indexed == 0:
            ok, retry = await probe_quota(cfg)
            if not ok:
                await set_pause(cfg, retry)
                await wait_for_quota(cfg)
            else:
                await asyncio.sleep(5)

    print(LOG, "MAX_ROUNDS", await counts(engine), flush=True)
    await engine.dispose()
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
