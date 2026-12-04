"""Operate the private tender analysis queue."""

import argparse
import asyncio
import json
import signal
from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.ai.jobs import process_one
from app.ai.provider import AnalysisError, provider_for
from app.ai.repository import enqueue, info, metrics, overview, snapshot
from app.core.config import Settings
from app.db.session import create_database_engine


async def execute(args: argparse.Namespace, settings: Settings) -> dict[str, Any]:
    if args.command == "config":
        provider = provider_for(settings)
        return {
            "provider": provider.name,
            "model": provider.model,
            "private_processing_allowed": settings.ai_allow_private_documents,
            "max_requests": settings.ai_max_requests,
        }
    engine = create_database_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        if args.command == "worker":
            provider_for(settings)
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, stop.set)

            async def work() -> None:
                while not stop.is_set():
                    try:
                        if await process_one(sessions, settings):
                            continue
                    except SQLAlchemyError:
                        pass
                    try:
                        await asyncio.wait_for(stop.wait(), 2)
                    except TimeoutError:
                        pass

            try:
                await asyncio.gather(*(work() for _ in range(settings.ai_max_concurrent_jobs)))
            finally:
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.remove_signal_handler(sig)
            return {"status": "stopped"}
        if args.command == "process":
            provider_for(settings)
            processed = 0
            while processed < args.limit and await process_one(sessions, settings):
                processed += 1
            return {"jobs_processed": processed}
        async with sessions.begin() as session:
            if args.command == "stats":
                return (await metrics(session, settings)).model_dump(mode="json")
            if args.command == "status":
                snap = await snapshot(session, args.tender, settings)
                return (await overview(session, snap, include_result=False)).model_dump(mode="json")
            job = await enqueue(session, settings, args.tender, retry=args.command == "retry")
            return info(job).model_dump(mode="json")
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("config", "worker", "stats"):
        commands.add_parser(name)
    for name in ("queue", "retry", "status"):
        commands.add_parser(name).add_argument("--tender", type=UUID, required=True)
    commands.add_parser("process").add_argument(
        "--limit", type=int, default=1, choices=range(1, 21)
    )
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(execute(args, Settings()))))
    except AnalysisError as exc:
        print(json.dumps({"error": exc.code}))
        return 1
    except (SQLAlchemyError, ValueError, OSError):
        print(json.dumps({"error": "analysis_configuration_or_database_error"}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
