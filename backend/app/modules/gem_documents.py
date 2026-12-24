"""Plan and queue a bounded GeM document backfill, inspect progress, or retry failures."""

import argparse
import asyncio
import json

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.cache import create_cache
from app.core.config import Settings
from app.db.session import create_database_engine
from app.repositories.acquisition_metrics import read_acquisition_metrics
from app.services.gem_coordinator import coordinate
from app.services.gem_documents import backfill, enabled, retry_failed


def bounded(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError("choose a limit from 1 to 100")
    return number


async def execute(args: argparse.Namespace) -> int:
    settings = Settings()
    if args.command == "fetch":
        from app.services.serverless_ingestion import run_cycle

        if not args.live_approved or not enabled(settings) or not settings.gem_budget_ready:
            print(json.dumps({"error": "pilot_authorization_and_budget_required"}))
            return 1
        limit = min(
            args.limit, settings.serverless_ingestion_document_limit, settings.gem_document_limit
        )
        result = await run_cycle(
            settings.model_copy(update={"serverless_ingestion_document_limit": limit}),
            mode="fetch",
        )
        print(json.dumps(result))
        return int(result["status"] != "ok")
    if args.command == "coordinate":
        if not args.live_approved or not (
            settings.gem_remote_enabled
            and settings.gem_budget_ready
            and 0 < settings.gem_document_limit <= 10
        ):
            print(json.dumps({"error": "pilot_authorization_and_limit_required"}))
            return 1
        result = await coordinate(settings)
        print(json.dumps(result))
        return int(result.get("status") not in {"succeeded", "already_coordinated"})
    if args.command != "status" and not getattr(args, "dry_run", False) and not enabled(settings):
        print(json.dumps({"error": "acquisition_disabled"}))
        return 1
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with sessions.begin() as session:
            if args.command == "backfill":
                result = await backfill(
                    session,
                    settings,
                    max_tenders=args.max_tenders,
                    max_documents=args.max_documents,
                    include_expired=args.include_expired,
                    dry_run=args.dry_run,
                )
            elif args.command == "retry":
                result = {
                    "queued": await retry_failed(
                        session, args.limit, resume_source=args.resume_source, settings=settings
                    )
                }
            else:
                async with create_cache(settings) as cache:
                    result = (await read_acquisition_metrics(session, settings, cache)).model_dump(
                        mode="json"
                    )
        print(json.dumps(result))
        return 0
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("backfill")
    plan.add_argument("--max-tenders", type=bounded, default=10)
    plan.add_argument("--max-documents", type=bounded, default=10)
    plan.add_argument("--include-expired", action="store_true")
    plan.add_argument("--dry-run", action="store_true")
    retry = sub.add_parser("retry")
    retry.add_argument("--limit", type=bounded, default=10)
    retry.add_argument(
        "--resume-source",
        action="store_true",
        help="Clear a source pause after reviewing access restrictions.",
    )
    sub.add_parser("status")
    fetch = sub.add_parser(
        "fetch", help="Refresh approved GeM listings and store verified PDFs only."
    )
    fetch.add_argument("--live-approved", action="store_true")
    fetch.add_argument("--limit", type=bounded, default=3)
    pilot = sub.add_parser(
        "coordinate", help="Start an approved pilot with an effective cap of 10."
    )
    pilot.add_argument("--live-approved", action="store_true")
    return asyncio.run(execute(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
