"""Loop bounded GeM chunks until >= TARGET stored docs are indexed with embeddings."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text

import app.db.models.document  # noqa: F401
import app.db.models.retrieval  # noqa: F401
import app.db.models.tender  # noqa: F401
from app.core.config import Settings
from app.db.session import create_database_engine

TARGET = 1000
STATE_PATH = Path("local-data/bulk_gem_until_target.state.json")
LOG_PREFIX = "[until-target]"


def load_state(default_page: int) -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except json.JSONDecodeError:
            pass
    return {"start_page": default_page, "rounds": 0}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")


async def counts(retries: int = 5) -> dict[str, int]:
    import asyncio

    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        engine = create_database_engine(Settings())
        try:
            async with engine.connect() as conn:
                row = (
                    (
                        await conn.execute(
                            text(
                                """
                            select
                              (select count(*) from tender_documents td
                                 join tenders t on t.id=td.tender_id
                                 where t.source_key='gem') as docs,
                              (select count(*) from document_acquisitions da
                                 join tender_documents td on td.id=da.document_id
                                 join tenders t on t.id=td.tender_id
                                 where t.source_key='gem' and da.status='stored') as stored,
                              (select count(*) from document_acquisitions da
                                 join tender_documents td on td.id=da.document_id
                                 join tenders t on t.id=td.tender_id
                                 where t.source_key='gem'
                                   and da.status in ('queued','fetching')) as queued,
                              (select count(*) from document_index_jobs j
                                 join document_versions dv on dv.id=j.version_id
                                 join tender_documents td on td.id=dv.document_id
                                 join tenders t on t.id=td.tender_id
                                 where t.source_key='gem' and j.status='ready') as indexed,
                              (select count(*) from document_index_jobs j
                                 join document_versions dv on dv.id=j.version_id
                                 join tender_documents td on td.id=dv.document_id
                                 join tenders t on t.id=td.tender_id
                                 where t.source_key='gem' and j.status<>'ready') as idx_pending,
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
        except Exception as exc:  # noqa: BLE001 - keep bulk runner alive on Neon blips
            last_exc = exc
            print(LOG_PREFIX, "counts_retry", attempt, type(exc).__name__, flush=True)
            await asyncio.sleep(min(30, 2 * attempt))
        finally:
            await engine.dispose()
    assert last_exc is not None
    raise last_exc


def run_chunk(
    *,
    start_page: int,
    pages: int,
    download_rounds: int,
    process_limit: int,
    skip_ingest: bool,
) -> int:
    cmd = [
        sys.executable,
        "scripts/bulk_gem_chunk.py",
        "--start-page",
        str(start_page),
        "--pages",
        str(max(pages, 1 if not skip_ingest else 1)),
        "--download-rounds",
        str(download_rounds),
        "--process-limit",
        str(process_limit),
    ]
    if skip_ingest:
        cmd.append("--skip-ingest")
    print(LOG_PREFIX, "running", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


async def amain() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=TARGET)
    parser.add_argument("--start-page", type=int, default=None)
    parser.add_argument("--max-rounds", type=int, default=500)
    args = parser.parse_args()

    state = load_state(args.start_page or 42)
    if args.start_page is not None:
        state["start_page"] = args.start_page
    state.setdefault("start_page", 42)
    save_state(state)

    import asyncio

    for round_no in range(1, args.max_rounds + 1):
        try:
            current = await counts()
        except Exception as exc:  # noqa: BLE001
            print(LOG_PREFIX, "counts_failed", type(exc).__name__, "sleeping", flush=True)
            await asyncio.sleep(20)
            continue

        state["rounds"] = state.get("rounds", 0) + 1
        state["last"] = current
        save_state(state)
        print(LOG_PREFIX, f"round={round_no}", current, f"page={state['start_page']}", flush=True)

        if (
            current["stored"] >= args.target
            and current["indexed"] >= args.target
            and current["idx_pending"] == 0
            and current["embeddings"] > 0
        ):
            print(LOG_PREFIX, "TARGET_REACHED", current, flush=True)
            return 0

        # Grow the stored corpus first; only fully drain when at/over target.
        try:
            if current["stored"] >= args.target and (
                current["idx_pending"] > 0 or current["indexed"] < args.target
            ):
                # Smaller batches avoid Neon timeouts during long Gemini waits.
                code = run_chunk(
                    start_page=state["start_page"],
                    pages=1,
                    download_rounds=5,
                    process_limit=20,
                    skip_ingest=True,
                )
            elif current["queued"] > 0 or current["stored"] < current["docs"]:
                # Finish downloads fast; light extract/index so rounds stay short.
                code = run_chunk(
                    start_page=state["start_page"],
                    pages=1,
                    download_rounds=80,
                    process_limit=10,
                    skip_ingest=True,
                )
            else:
                pages = 4
                code = run_chunk(
                    start_page=state["start_page"],
                    pages=pages,
                    download_rounds=80,
                    process_limit=10,
                    skip_ingest=False,
                )
                if code == 0:
                    state["start_page"] = int(state["start_page"]) + pages
                    save_state(state)
        except Exception as exc:  # noqa: BLE001
            print(LOG_PREFIX, "round_error", type(exc).__name__, exc, flush=True)
            await asyncio.sleep(15)
            continue

        if code != 0:
            print(LOG_PREFIX, "chunk_failed", code, "sleeping", flush=True)
            await asyncio.sleep(10)
        else:
            await asyncio.sleep(2)

    print(LOG_PREFIX, "MAX_ROUNDS", await counts(), flush=True)
    return 1


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(amain()))
