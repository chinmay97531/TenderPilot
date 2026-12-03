"""Import a saved official NICSI notice page into the configured catalog."""

import argparse
import asyncio
from pathlib import Path

from app.core.config import Settings
from app.integrations.tenders.gem import SnapshotFormatError
from app.services.tender_ingestion import ingest_gem_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "snapshot", type=Path, help="Saved public NICSI GeM notice page (UTF-8 HTML)"
    )
    args = parser.parse_args()
    try:
        result = asyncio.run(ingest_gem_snapshot(Settings(), args.snapshot))
    except (OSError, SnapshotFormatError) as exc:
        parser.exit(1, f"Import failed ({type(exc).__name__}). Check the supplied snapshot.\n")
    print(
        f"Job {result.job_id}: {result.seen} notices processed, "
        f"{result.changed} created or updated."
    )


if __name__ == "__main__":
    main()
