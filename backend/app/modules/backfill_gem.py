"""Audit or backfill private GeM records from local PostgreSQL metadata."""

import argparse
import asyncio
import json
from dataclasses import asdict

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import database_url
from app.services.gem_backfill import audit_gem_backfill


async def execute(*, apply: bool) -> None:
    settings = Settings()
    url = database_url(settings)
    if url.host not in {"127.0.0.1", "localhost", "::1"} or any(
        key in url.query for key in ("host", "port")
    ):
        raise ValueError("This command requires local PostgreSQL.")
    report = await audit_gem_backfill(settings, apply=apply)
    payload = asdict(report)
    payload.update(
        before=dict(report.before), after=dict(report.after), parents=dict(report.parents)
    )
    print(json.dumps(payload, indent=2, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Report projected changes (default).")
    mode.add_argument("--apply", action="store_true", help="Apply private normalization changes.")
    args = parser.parse_args()
    try:
        asyncio.run(execute(apply=args.apply))
    except (SQLAlchemyError, OSError, ValueError) as exc:
        parser.exit(1, f"GeM backfill failed ({type(exc).__name__}). Check local PostgreSQL.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
