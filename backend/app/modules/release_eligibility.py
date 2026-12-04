"""Publish independently reviewed rules for an already-public tender."""

import argparse
import asyncio
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.exceptions import HTTPException

from app.core.config import Settings
from app.db.session import create_database_engine
from app.eligibility.repository import release_review
from app.eligibility.rules import RuleSet

ROOT = Path(__file__).resolve().parents[3]


def load_rules(path: Path) -> RuleSet:
    source = path.resolve()
    if not source.is_relative_to(ROOT) or not source.is_file() or source.stat().st_size > 250_000:
        raise ValueError
    return RuleSet.model_validate_json(source.read_bytes())


async def release(tender: UUID, analysis: UUID, review: RuleSet) -> tuple[UUID, int]:
    settings = Settings()
    engine = create_database_engine(settings)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False).begin() as session:
            row = await release_review(session, settings, tender, analysis, review)
            return row.id, row.revision
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tender", type=UUID, required=True)
    parser.add_argument("--analysis", type=UUID, required=True)
    parser.add_argument("--rules", type=Path, required=True)
    parser.add_argument(
        "--confirm-release",
        action="store_true",
        help="Confirm manual rule review and authority to republish each excerpt.",
    )
    args = parser.parse_args()
    if not args.confirm_release:
        parser.error("Reviewed rules and independent publication authorization are required.")
    try:
        ident, revision = asyncio.run(release(args.tender, args.analysis, load_rules(args.rules)))
    except (HTTPException, ValueError, OSError, RecursionError):
        print(json.dumps({"status": "release_rejected"}))
        return 1
    print(json.dumps({"release_id": str(ident), "revision": revision}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
