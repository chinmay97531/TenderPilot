"""Import authorized PDFs, process pending jobs, or inspect the local document queue."""

import argparse
import asyncio
import json
import signal
from pathlib import Path
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.tender import Tender, TenderDocument
from app.db.session import create_database_engine
from app.integrations.tenders.gem_http import ProbeError, retry_deadline
from app.repositories.documents import document_metrics
from app.retrieval.jobs import process_index
from app.schemas.documents import DocumentVersionInfo
from app.services.document_acquisition import DOCUMENT_TYPES, import_local, import_remote
from app.services.document_jobs import enqueue_again, process_one
from app.services.document_storage import DocumentError


async def execute(args: argparse.Namespace) -> dict[str, object]:
    settings = Settings()
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        if args.command == "worker":
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, stop.set)

            async def work() -> None:
                while not stop.is_set():
                    try:
                        extracted = await process_one(sessions, settings)
                        indexed = await process_index(sessions, settings)
                        if extracted or indexed:
                            continue
                    except SQLAlchemyError:
                        pass
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=2)
                    except TimeoutError:
                        pass

            try:
                await asyncio.gather(*(work() for _ in range(settings.document_worker_concurrency)))
            finally:
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.remove_signal_handler(sig)
            return {"status": "stopped"}
        if args.command == "process":
            done = 0
            while done < args.limit:
                if not (
                    await process_one(sessions, settings) or await process_index(sessions, settings)
                ):
                    break
                done += 1
            return {"jobs_processed": done}
        async with sessions.begin() as session:
            if args.command == "assistant-access":
                document = await session.get(TenderDocument, args.document, with_for_update=True)
                if document is None:
                    raise DocumentError("document_not_found")
                if args.mode == "publish":
                    tender = await session.get(Tender, document.tender_id)
                    if (
                        not tender
                        or not tender.catalog_visible
                        or document.processing_status == "unverified"
                    ):
                        raise DocumentError("document_not_eligible_for_publication")
                document.assistant_searchable = args.mode == "publish"
                return {
                    "document_id": str(document.id),
                    "searchable": document.assistant_searchable,
                }
            if args.command == "show":
                record = await session.get(DocumentVersion, args.version)
                if record is None:
                    raise DocumentError("document_version_not_found")
                return DocumentVersionInfo.model_validate(record).model_dump(mode="json")
            if args.command == "stats":
                return (await document_metrics(session)).model_dump(mode="json")
            if args.command in {"retry", "reprocess"}:
                return {
                    "queued": await enqueue_again(
                        session, args.version, reprocess=args.command == "reprocess"
                    )
                }
            if args.command == "import":
                version = await import_local(
                    session, settings, args.tender, args.path, args.kind, args.title
                )
            else:
                version = await import_remote(
                    session, settings, args.tender, args.document, approved=args.live_approved
                )
            return {
                "id": str(version.id),
                "document_id": str(version.document_id),
                "version": version.version_number,
                "status": version.status,
                "bytes": version.size_bytes,
            }
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    local = sub.add_parser("import")
    local.add_argument("--tender", type=UUID, required=True)
    local.add_argument("--path", type=Path, required=True)
    local.add_argument("--kind", choices=DOCUMENT_TYPES, default="bid")
    local.add_argument(
        "--title", help="Use the same title and kind to add a version of a local document."
    )
    remote = sub.add_parser("acquire")
    remote.add_argument("--tender", type=UUID, required=True)
    remote.add_argument("--document", type=UUID, required=True)
    remote.add_argument("--live-approved", action="store_true")
    remote.add_argument(
        "--queue", action="store_true", help="Send an authorized acquisition to Celery."
    )
    process = sub.add_parser("process")
    process.add_argument("--limit", type=int, default=1)
    sub.add_parser("worker")
    sub.add_parser("stats")
    access = sub.add_parser("assistant-access", help="Publish approved sources or withdraw access.")
    access.add_argument("--document", type=UUID, required=True)
    access.add_argument("--mode", choices=("publish", "withdraw"), required=True)
    for action in ("show", "retry", "reprocess"):
        sub.add_parser(action).add_argument("--version", type=UUID, required=True)
    args = parser.parse_args()
    if args.command == "process" and not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    try:
        if args.command == "acquire" and args.queue:
            settings = Settings()
            if (
                not args.live_approved
                or not settings.fetch_data
                or not settings.gem_live_authorized
            ):
                raise DocumentError("access_disabled")
            from app.workers.celery_app import celery_app

            queued = celery_app.send_task(
                "tenderpilot.acquire_gem_document", args=[str(args.tender), str(args.document)]
            )
            print(json.dumps({"task_id": queued.id}))
            return 0
        report = asyncio.run(execute(args))
    except ProbeError as error:
        retry = retry_deadline(error.retry_after)
        print(
            json.dumps({"error": error.code, "retry_after": retry.isoformat() if retry else None})
        )
        return 1
    except DocumentError as error:
        print(json.dumps({"error": error.code}))
        return 1
    except (ValueError, OSError, SQLAlchemyError):
        print(json.dumps({"error": "document_configuration_or_storage_error"}))
        return 1
    print(json.dumps(report))
    return int(report.get("queued") is False)


if __name__ == "__main__":
    raise SystemExit(main())
