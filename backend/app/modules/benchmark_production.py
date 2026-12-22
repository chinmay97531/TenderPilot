"""Measure local TenderPilot workloads in the disposable benchmark Compose stack."""

import argparse
import asyncio
import json
import math
import platform
import resource
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from secrets import token_hex
from time import perf_counter, process_time
from typing import Any
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource
from redis.asyncio import Redis
from sqlalchemy import event, text
from sqlalchemy.engine import Connection, ExecutionContext
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker

from app.accounts.security import ACCESS, access_token
from app.alerts.service import dispatch_alerts
from app.core.config import Settings
from app.modules.benchmark_production_seed import CHUNKS, OWNER_NOTICES, OWNER_SAVED, USERS, seed

DATABASE = "tenderpilot_test"
ROLE = "benchmark"
CLUSTER = "tenderpilot-performance-disposable"
LOCK = 545012123
ORIGIN = "http://localhost:3000"


class BenchmarkSettings(Settings):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def settings() -> BenchmarkSettings:
    return BenchmarkSettings(
        _env_file=None,
        app_env="development",
        log_level="WARNING",
        cors_origins=[ORIGIN],
        database_url=SecretStr(f"postgresql+asyncpg://{ROLE}@127.0.0.1:55432/{DATABASE}"),
        database_ssl_mode="disable",
        redis_url=SecretStr("redis://127.0.0.1:6391/0"),
        auth_signing_key=SecretStr(token_hex(32)),
        auth_access_seconds=1800,
        dev_catalog_enabled=True,
        dev_catalog_token=SecretStr(token_hex(32)),
        rag_enabled=True,
        rag_provider="mock",
        rag_dimensions=64,
    )


async def require_disposable(connection: AsyncConnection) -> None:
    identity = (
        await connection.execute(
            text("SELECT current_database(), current_user, current_setting('cluster_name')")
        )
    ).one()
    if tuple(identity) != (DATABASE, ROLE, CLUSTER):
        raise RuntimeError("The benchmark only accepts the dedicated disposable PostgreSQL cluster")
    acquired = await connection.scalar(text("SELECT pg_try_advisory_lock(:lock)"), {"lock": LOCK})
    if not acquired:
        raise RuntimeError("Another benchmark is running in this PostgreSQL cluster")
    populated = await connection.scalar(
        text("SELECT EXISTS (SELECT FROM tenders) OR EXISTS (SELECT FROM users)")
    )
    if populated:
        raise RuntimeError(
            "Use a fresh benchmark Compose project: tender or user rows already exist"
        )
    await connection.commit()


def nearest_rank(values: Sequence[float], percentile: int) -> float:
    return sorted(values)[math.ceil(len(values) * percentile / 100) - 1]


@dataclass
class Statement:
    sql: str
    parameters: tuple[Any, ...]
    started: float
    elapsed: float = 0


@dataclass
class SQLMeter:
    count: int = 0
    capture: bool = False
    statements: list[Statement] = field(default_factory=list)

    def before(
        self,
        connection: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext | None,
        executemany: bool,
    ) -> None:
        self.count += 1
        if self.capture and not executemany and explainable(statement):
            self.statements.append(Statement(statement, tuple(parameters), perf_counter()))

    def after(
        self,
        connection: Connection,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: ExecutionContext | None,
        executemany: bool,
    ) -> None:
        if (
            self.capture
            and self.statements
            and self.statements[-1].sql == statement
            and not self.statements[-1].elapsed
        ):
            entry = self.statements[-1]
            entry.elapsed = perf_counter() - entry.started


def explainable(statement: str) -> bool:
    sql = " ".join(statement.upper().split())
    return sql.startswith(("SELECT ", "WITH VERSIONS AS ")) and not any(
        unsafe in sql
        for unsafe in (
            "PG_ADVISORY_",
            " FOR UPDATE",
            " FOR NO KEY UPDATE",
            " FOR SHARE",
            " FOR KEY SHARE",
        )
    )


def plan_accesses(node: dict[str, Any]) -> list[dict[str, Any]]:
    accesses = []
    if "Relation Name" in node or "Index Name" in node:
        accesses.append(
            {
                "node": node["Node Type"],
                "relation": node.get("Relation Name"),
                "index": node.get("Index Name"),
                "actual_rows_per_loop": node["Actual Rows"],
                "actual_loops": node["Actual Loops"],
            }
        )
    for child in node.get("Plans", []):
        accesses.extend(plan_accesses(child))
    return accesses


async def explain(engine: AsyncEngine, statements: list[Statement], limit: int) -> list[Any]:
    if not limit:
        return []
    distinct: dict[str, Statement] = {}
    for statement in sorted(statements, key=lambda query: query.elapsed, reverse=True):
        distinct.setdefault(statement.sql, statement)
    answers = []
    async with engine.connect() as connection:
        await connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        for statement in list(distinct.values())[:limit]:
            result = await connection.exec_driver_sql(
                "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement.sql, statement.parameters
            )
            value = result.scalar_one()
            plan = (json.loads(value) if isinstance(value, str) else value)[0]
            root = plan["Plan"]
            answers.append(
                {
                    "execution_ms": plan["Execution Time"],
                    "planning_ms": plan["Planning Time"],
                    "root": root["Node Type"],
                    "shared_hits": root.get("Shared Hit Blocks", 0),
                    "shared_reads": root.get("Shared Read Blocks", 0),
                    "temp_written": root.get("Temp Written Blocks", 0),
                    "accesses": plan_accesses(root),
                }
            )
    return answers


def emit(data: dict[str, Any]) -> None:
    print(json.dumps(data), flush=True)


async def measure(
    engine: AsyncEngine,
    name: str,
    operation: Callable[[], Awaitable[Any]],
    validate: Callable[[Any], bool],
    samples: int,
    plans: int,
    *,
    warmup: bool = True,
    before: Callable[[], Awaitable[Any]] | None = None,
    after: Callable[[], Awaitable[Any]] | None = None,
) -> None:
    meter = SQLMeter()
    sql_counts = []
    timings = []
    cpu = 0.0
    outcomes = []
    for i in range(-1 if warmup else 0, samples):
        if before:
            await before()
        meter.count = 0
        meter.capture = i == 0 and plans > 0
        event.listen(engine.sync_engine, "before_cursor_execute", meter.before)
        event.listen(engine.sync_engine, "after_cursor_execute", meter.after)
        try:
            cpu_start = process_time()
            started = perf_counter()
            result = await operation()
            elapsed = (perf_counter() - started) * 1000
            cpu_elapsed = process_time() - cpu_start
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", meter.before)
            event.remove(engine.sync_engine, "after_cursor_execute", meter.after)
        if not validate(result):
            raise RuntimeError(f"Unexpected result from workload {name}")
        if after:
            await after()
        if i >= 0:
            timings.append(elapsed)
            cpu += cpu_elapsed
            sql_counts.append(meter.count)
            if name.startswith("alerts_"):
                outcomes.append(sum(result.values()))
    emit(
        {
            "workload": name,
            "samples": samples,
            "request_ms": (
                {f"p{p}": round(nearest_rank(timings, p), 2) for p in (50, 95, 99)}
                if samples > 1
                else {"single_sample": round(timings[0], 2)}
            ),
            "runner_cpu_ms": round(cpu * 1000, 2),
            "serial_ops_per_second": round(samples * 1000 / sum(timings), 3),
            "sql_calls": {"min": min(sql_counts), "max": max(sql_counts)},
            **(
                {"notifications_created": {"min": min(outcomes), "max": max(outcomes)}}
                if outcomes
                else {}
            ),
            "plans": await explain(engine, meter.statements, plans),
        }
    )


async def workload_run(count: int, samples: int, plans: int) -> None:
    # app.main constructs its default application at import time. Do not read
    # the development dotenv even when this harness runs from the workspace.
    with patch.dict(Settings.model_config, {"env_file": None}):
        from app.main import create_app

    cfg = settings()
    app = create_app(cfg)
    async with app.router.lifespan_context(app):
        engine: AsyncEngine = app.state.engine
        sessions: async_sessionmaker[AsyncSession] = app.state.sessions
        cache: Redis = app.state.cache
        async with engine.connect() as lock:
            await require_disposable(lock)
            try:
                async with sessions.begin() as session:
                    fixture = await seed(session, cfg, count)
                async with engine.begin() as connection:
                    await connection.exec_driver_sql("ANALYZE")
                    postgres = (
                        await connection.execute(
                            text(
                                "SELECT current_setting('server_version'), "
                                "pg_database_size(current_database()), "
                                "(SELECT version_num FROM alembic_version)"
                            )
                        )
                    ).one()
                emit(
                    {
                        "tenders": count,
                        "visible_tenders": count - count // 13,
                        "users": USERS,
                        "owner_saved": OWNER_SAVED,
                        "owner_initial_notices": OWNER_NOTICES,
                        "target_chunks": CHUNKS,
                        "concurrency": 1,
                        "postgres": postgres[0],
                        "seeded_db_bytes": postgres[1],
                        "migration": postgres[2],
                        "python": platform.python_version(),
                        "system": platform.system(),
                        "architecture": platform.machine(),
                    }
                )
                token = cfg.dev_catalog_token
                if token is None:
                    raise RuntimeError("Synthetic preview token unavailable")
                async with AsyncClient(
                    transport=ASGITransport(app=app, client=("127.0.0.1", 50000)),
                    base_url="http://localhost",
                    headers={
                        "Origin": ORIGIN,
                        "Authorization": f"Bearer {token.get_secret_value()}",
                    },
                    cookies={ACCESS: access_token(cfg, fixture.user, fixture.session)},
                ) as client:
                    api = cfg.api_v1_prefix
                    tender = f"/tenders/{fixture.tender}"
                    private = "/development" + tender

                    async def request(path: str, **kwargs: Any) -> Any:
                        response = await client.request(
                            "POST" if "json" in kwargs else "GET", api + path, **kwargs
                        )
                        response.raise_for_status()
                        return response.json()

                    async def check(
                        name: str,
                        path: str,
                        validate: Callable[[Any], bool],
                        **kwargs: Any,
                    ) -> None:
                        async def operation() -> Any:
                            return await request(path, **kwargs)

                        await measure(engine, name, operation, validate, samples, plans)

                    await check(
                        "catalog_listing",
                        "/tenders",
                        lambda body: (
                            len(body["items"]) == 20 and body["total"] == count - count // 13
                        ),
                    )
                    await check(
                        "catalog_filtered",
                        "/tenders",
                        lambda body: (
                            0 < body["total"] < count
                            and all(item["state"] == "Delhi" for item in body["items"])
                        ),
                        params={"state": "Delhi", "status": "active", "max_value": "450000"},
                    )
                    await check(
                        "catalog_search",
                        "/tenders",
                        lambda body: (
                            len(body["items"]) == 20
                            and all("Water pumps" in item["title"] for item in body["items"])
                        ),
                        params={"q": "water pumps", "status": "active"},
                    )

                    await check(
                        "catalog_detail", tender, lambda body: body["id"] == str(fixture.tender)
                    )
                    await check(
                        "catalog_overview",
                        "/tenders/overview",
                        lambda body: body["freshness"][0]["total"] == count - count // 13,
                    )
                    await check(
                        "catalog_imported",
                        "/tenders",
                        lambda body: len(body["items"]) == 20,
                        params={"sort": "imported", "imported_from": "2000-01-01"},
                    )

                    async def recommend() -> Any:
                        return await request("/recommendations")

                    async def recommendation_keys() -> list[str]:
                        return [
                            key
                            async for key in cache.scan_iter(
                                match=f"*recommendations:{fixture.user}:*"
                            )
                        ]

                    async def evict_recommendations() -> None:
                        keys = await recommendation_keys()
                        if keys:
                            await cache.delete(*keys)

                    async def check_cached() -> None:
                        if len(await recommendation_keys()) != 1:
                            raise RuntimeError(
                                "Expected one cached recommendation page for the owner"
                            )

                    def valid_recommendations(body: Any) -> bool:
                        return len(body) == 10 and all(item["reasons"] for item in body)

                    cache_before = await cache.info("stats")
                    await measure(
                        engine,
                        "recommendations_cold",
                        recommend,
                        valid_recommendations,
                        samples,
                        plans,
                        before=evict_recommendations,
                        after=check_cached,
                    )
                    cache_cold = await cache.info("stats")
                    if (
                        cache_cold["keyspace_misses"] - cache_before["keyspace_misses"]
                        != samples + 1
                    ):
                        raise RuntimeError("Cold recommendation calls did not miss Valkey")
                    await measure(
                        engine,
                        "recommendations_warm",
                        recommend,
                        valid_recommendations,
                        samples,
                        plans,
                    )
                    cache_warm = await cache.info("stats")
                    if cache_warm["keyspace_hits"] - cache_cold["keyspace_hits"] != samples + 1:
                        raise RuntimeError("Warm recommendation calls did not hit Valkey")
                    await check("saved_listing", "/saved-tenders", lambda body: len(body) == 20)
                    await check(
                        "saved_relevance",
                        "/saved-tenders",
                        lambda body: len(body) == 20 and body[0]["relevance"] is not None,
                        params={"sort": "relevance"},
                    )
                    await check("inbox_listing", "/notifications", lambda body: len(body) == 20)
                    await check(
                        "inbox_unread",
                        "/notifications/unread-count",
                        lambda body: body["unread"] == OWNER_NOTICES // 2,
                    )
                    await check(
                        "eligibility_public",
                        tender + "/eligibility",
                        lambda body: (
                            body["status"] == "ready"
                            and bool(body["assessment"]["result"]["findings"])
                        ),
                    )
                    await check(
                        "eligibility_preview",
                        private + "/eligibility",
                        lambda body: (
                            body["review"]["stage"] == "reviewed"
                            and not body["assessment"]["stale"]
                        ),
                    )
                    await check(
                        "preparation_preview",
                        private + f"/preparation/{fixture.workspace}",
                        lambda body: bool(body["tasks"]) and not body["stale"],
                    )
                    await check(
                        "hybrid_preview",
                        private + "/documents/search",
                        lambda body: (
                            len(body) == 5
                            and all(item["tender_id"] == str(fixture.tender) for item in body)
                        ),
                        json={"query": "performance bank guarantee", "mode": "hybrid", "top_k": 5},
                    )

                async def dispatch() -> dict[str, int]:
                    return await dispatch_alerts(sessions, now=fixture.now)

                await measure(
                    engine,
                    "alerts_first_dispatch",
                    dispatch,
                    lambda result: result["saved_search"] > 0 and result["recommendation"] > 0,
                    1,
                    plans,
                    warmup=False,
                )
                await measure(
                    engine,
                    "alerts_next_dispatches",
                    dispatch,
                    lambda result: result["saved_search"] >= 0,
                    samples,
                    plans,
                    warmup=False,
                )
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                emit(
                    {"python_peak_rss_bytes": rss if platform.system() == "Darwin" else rss * 1024}
                )
            finally:
                await lock.execute(text("SELECT pg_advisory_unlock(:lock)"), {"lock": LOCK})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenders", type=int, choices=(1000, 10000, 50000), required=True)
    parser.add_argument("--samples", type=int, choices=range(10, 101), default=30, metavar="10–100")
    parser.add_argument("--plans", type=int, choices=range(5), default=2, metavar="0–4")
    args = parser.parse_args()
    asyncio.run(workload_run(args.tenders, args.samples, args.plans))


if __name__ == "__main__":
    main()
