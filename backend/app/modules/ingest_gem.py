"""Run a bounded, private GeM listing import after automated access is authorized."""

import argparse
import asyncio
import json
import signal
from dataclasses import asdict
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.integrations.tenders.gem_connector import GemConnector
from app.services.gem_ingestion import GemReport, GemRunOptions, run_gem


async def execute(options: GemRunOptions) -> GemReport:
    settings = Settings()
    if not settings.gem_remote_enabled:
        return GemReport(status="failed", error="fetch_disabled", dry_run=options.dry_run)
    if settings.app_env == "production":
        settings.validate_process("worker")
    task = asyncio.current_task()
    assert task is not None
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)
    try:
        return await run_gem(
            settings,
            GemConnector(authorized=True, settings=settings, request_delay=options.request_delay),
            options,
        )
    finally:
        loop.remove_signal_handler(signal.SIGTERM)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-pages", type=int, default=2, help="Maximum 10 listing pages.")
    parser.add_argument("--start-page", type=int, help="Start at this page. Default: first page.")
    parser.add_argument("--request-delay", type=float, default=2, help="Seconds between requests.")
    parser.add_argument(
        "--max-records", type=int, default=100, help="Record cap between 10 and 100."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate listings without storing tender rows. Request reservations still apply.",
    )
    parser.add_argument("--resume", type=UUID, help="Resume the next page saved by this run ID.")
    parser.add_argument(
        "--live-approved",
        action="store_true",
        help="Confirm written permission and the applicable limits for automated ingestion.",
    )
    args = parser.parse_args()
    if args.resume and args.start_page is not None:
        parser.error("--start-page and --resume cannot be combined.")
    if not args.live_approved:
        print(json.dumps({"status": "blocked", "error": "access_disabled"}))
        return 2

    try:
        options = GemRunOptions(
            max_pages=args.max_pages,
            start_page=args.start_page if args.start_page is not None else 1,
            request_delay=args.request_delay,
            max_records=args.max_records,
            dry_run=args.dry_run,
            resume=args.resume,
        )
        report = asyncio.run(execute(options))
    except ValidationError as exc:
        parser.error(
            "Invalid options or settings. Check: "
            + ", ".join(
                str(item["loc"][0]) for item in exc.errors(include_input=False, include_url=False)
            )
        )
    except (SQLAlchemyError, OSError, ValueError):
        print(json.dumps({"status": "failed", "error": "database_or_configuration"}))
        return 1
    except KeyboardInterrupt:
        print(json.dumps({"status": "failed", "error": "cancelled"}))
        return 130

    print(json.dumps(asdict(report), default=str))
    if report.error == "cancelled":
        return 130
    return int(report.status != "succeeded")


if __name__ == "__main__":
    raise SystemExit(main())
