import asyncio
import logging
import ssl
from time import perf_counter

from asyncpg.exceptions import CannotConnectNowError, PostgresConnectionError  # type: ignore[import-untyped]
from celery import Celery
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.alerts.spec import ALERT_BEAT_SECONDS
from app.core.config import Settings
from app.core.logging import configure_logging
from app.db.session import create_database_engine
from app.demo.config import DemoSettings
from app.services.document_jobs import process_one
from app.services.tender_ingestion import ingest_gem_snapshot

logger = logging.getLogger(__name__)


def create_celery(settings: Settings) -> Celery:
    demo = DemoSettings.from_env()
    if demo:
        demo.validate_app(settings)
    settings.validate_process("worker", isolated_demo=demo is not None)
    configure_logging(settings.log_level)
    broker = settings.celery_broker_url.get_secret_value()
    result_backend = settings.celery_result_backend.get_secret_value()
    tls = {"ssl_cert_reqs": ssl.CERT_REQUIRED, "ssl_check_hostname": True}
    app = Celery(
        "tenderpilot",
        broker=broker,
        backend=result_backend,
    )
    app.conf.update(
        broker_use_ssl=tls if broker.startswith("rediss://") else False,
        redis_backend_use_ssl=tls if result_backend.startswith("rediss://") else None,
        broker_connection_timeout=settings.cache_connect_timeout,
        redis_socket_connect_timeout=settings.cache_connect_timeout,
        redis_socket_timeout=settings.cache_socket_timeout or settings.cache_connect_timeout,
        accept_content=["json"],
        task_serializer="json",
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_default_queue=settings.celery_queue,
        worker_concurrency=settings.celery_worker_concurrency,
        task_soft_time_limit=settings.celery_task_soft_time_limit,
        task_time_limit=settings.celery_task_time_limit,
        task_acks_late=True,
        task_acks_on_failure_or_timeout=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
        task_publish_retry=True,
        task_publish_retry_policy={"max_retries": settings.celery_task_max_retries},
        task_annotations={
            "*": {
                "max_retries": settings.celery_task_max_retries,
                "default_retry_delay": settings.celery_task_retry_delay,
            }
        },
        result_expires=3600,
    )

    @app.task(name="tenderpilot.probe", shared=False)
    def probe() -> dict[str, str]:
        return {"status": "ok"}

    @app.task(
        name="tenderpilot.ingest_gem_snapshot",
        shared=False,
        autoretry_for=(OSError, OperationalError, InterfaceError),
        retry_backoff=True,
        rate_limit="1/m",
    )
    def ingest_snapshot() -> dict[str, str | int]:
        if settings.gem_snapshot_path is None:
            return {"status": "disabled"}
        result = asyncio.run(ingest_gem_snapshot(settings, settings.gem_snapshot_path))
        return {"job_id": str(result.job_id), "seen": result.seen, "changed": result.changed}

    @app.task(
        name="tenderpilot.process_document",
        shared=False,
        ignore_result=True,
        soft_time_limit=settings.document_timeout_seconds + 10,
        time_limit=settings.document_timeout_seconds + 20,
    )
    def process_document() -> None:
        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await process_one(async_sessionmaker(engine, expire_on_commit=False), settings)
            finally:
                await engine.dispose()

        asyncio.run(execute())

    @app.task(
        name="tenderpilot.dispatch_alerts",
        shared=False,
        ignore_result=True,
        autoretry_for=(
            OperationalError,
            InterfaceError,
            CannotConnectNowError,
            PostgresConnectionError,
        ),
        retry_backoff=True,
    )
    def dispatch_alerts() -> None:
        from app.alerts.service import dispatch_alerts as deliver

        async def execute() -> None:
            started = perf_counter()
            engine = create_database_engine(settings)
            try:
                counts = await deliver(async_sessionmaker(engine, expire_on_commit=False))
                logger.info(
                    "alerts.dispatched",
                    extra={
                        "event_fields": {
                            "duration_ms": round((perf_counter() - started) * 1000, 2),
                            "created": counts,
                        }
                    },
                )
            except Exception as exc:
                logger.error(
                    "alerts.failed", extra={"event_fields": {"error_type": type(exc).__name__}}
                )
                raise
            finally:
                await engine.dispose()

        asyncio.run(execute())

    schedule = {
        "dispatch-alerts": {
            "task": "tenderpilot.dispatch_alerts",
            "schedule": ALERT_BEAT_SECONDS,
        }
    }
    if settings.gem_snapshot_path is not None and settings.gem_sync_interval_seconds:
        schedule["ingest-gem-snapshot"] = {
            "task": "tenderpilot.ingest_gem_snapshot",
            "schedule": settings.gem_sync_interval_seconds,
        }
    app.conf.beat_schedule = schedule

    return app


celery_app = create_celery(Settings())
