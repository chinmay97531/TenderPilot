"""Import a permitted GeM listing JSON capture into the private catalog."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.services.source_ingestion import ingest_gem_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Local GeM listing JSON response")
    args = parser.parse_args()
    try:
        result = asyncio.run(ingest_gem_json(Settings(), args.capture))
    except (ValueError, SQLAlchemyError, OSError) as exc:
        parser.exit(1, f"Import failed ({type(exc).__name__}). Check database and migrations.\n")
    fields = asdict(result)
    fields.pop("checkpoint")
    print(json.dumps(fields, default=str))
    if result.status == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
