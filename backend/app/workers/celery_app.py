import asyncio
import logging
import ssl
from time import perf_counter
from uuid import UUID

from asyncpg.exceptions import CannotConnectNowError, PostgresConnectionError  # type: ignore[import-untyped]
from celery import Celery
from sqlalchemy import update
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.ai.jobs import process_one as process_analysis
from app.alerts.spec import ALERT_BEAT_SECONDS
from app.core.config import Settings
from app.core.logging import configure_logging
from app.db.models.tender import TenderSource
from app.db.session import create_database_engine
from app.demo.config import DemoSettings
from app.integrations.tenders.gem_connector import GEM, GemConnector
from app.integrations.tenders.gem_http import ProbeError
from app.retrieval.jobs import process_index
from app.services.document_acquisition import import_remote
from app.services.document_jobs import process_one
from app.services.document_storage import DocumentError
from app.services.gem_documents import enabled as document_acquisition_enabled
from app.services.gem_documents import run_batch
from app.services.gem_ingestion import GemRunOptions, run_gem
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
        if not settings.fetch_data or settings.gem_snapshot_path is None:
            return {"status": "disabled"}
        result = asyncio.run(ingest_gem_snapshot(settings, settings.gem_snapshot_path))
        return {"job_id": str(result.job_id), "seen": result.seen, "changed": result.changed}

    @app.task(
        name="tenderpilot.sync_gem",
        shared=False,
        rate_limit="1/m",
        soft_time_limit=100,
        time_limit=120,
    )
    def sync_gem() -> dict[str, str | int | None]:
        if not settings.fetch_data or not settings.gem_live_authorized:
            return {"status": "disabled"}

        async def execute() -> dict[str, str | int | None]:
            report = await run_gem(
                settings,
                GemConnector(authorized=True, settings=settings, request_delay=2),
                GemRunOptions(),
            )
            if report.error in {"access_restricted", "missing_csrf", "ambiguous_csrf"}:
                engine = create_database_engine(settings)
                try:
                    async with engine.begin() as connection:
                        await connection.execute(
                            update(TenderSource)
                            .where(TenderSource.key == GEM.code)
                            .values(enabled=False)
                        )
                finally:
                    await engine.dispose()
            fields = {
                "status": report.status,
                "error": report.error,
                "pages": report.pages_fetched,
                "inserted": report.inserted,
                "updated": report.updated,
                "run_id": str(report.run_id) if report.run_id else None,
            }
            logger.info("gem.sync", extra={"event_fields": fields})
            return fields

        return asyncio.run(execute())

    @app.task(
        name="tenderpilot.acquire_gem_document",
        shared=False,
        rate_limit="1/m",
        soft_time_limit=settings.document_timeout_seconds + 35,
        time_limit=settings.document_timeout_seconds + 50,
    )
    def acquire_gem_document(tender: str, document: str) -> dict[str, str]:
        if not settings.fetch_data or not settings.gem_live_authorized:
            return {"status": "disabled"}

        async def execute() -> dict[str, str]:
            engine = create_database_engine(settings)
            try:
                async with async_sessionmaker(engine, expire_on_commit=False).begin() as session:
                    version = await import_remote(
                        session,
                        settings,
                        UUID(tender),
                        UUID(document),
                        approved=True,
                        skip_existing=True,
                    )
                    return {"status": "stored", "version_id": str(version.id)}
            except (DocumentError, ProbeError) as exc:
                return {"status": "failed", "error": exc.code}
            finally:
                await engine.dispose()

        return asyncio.run(execute())

    acquisition_seconds = settings.gem_document_batch_size * (
        settings.document_timeout_seconds + int(settings.gem_document_request_delay_seconds) + 45
    )

    @app.task(
        name="tenderpilot.acquire_gem_documents",
        shared=False,
        ignore_result=True,
        rate_limit="2/m",
        soft_time_limit=acquisition_seconds,
        time_limit=acquisition_seconds + 30,
    )
    def acquire_gem_documents(scheduled: bool = False) -> None:
        if demo or not document_acquisition_enabled(settings):
            return

        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await run_batch(engine, settings, scheduled=scheduled)
            finally:
                await engine.dispose()

        asyncio.run(execute())

    @app.task(
        name="tenderpilot.process_document",
        shared=False,
        ignore_result=True,
        soft_time_limit=settings.document_timeout_seconds + 35,
        time_limit=settings.document_timeout_seconds + 50,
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
        name="tenderpilot.index_document",
        shared=False,
        ignore_result=True,
        soft_time_limit=120,
        time_limit=140,
    )
    def index_document() -> None:
        if not settings.rag_enabled or not settings.embedding_available:
            return

        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await process_index(async_sessionmaker(engine, expire_on_commit=False), settings)
            finally:
                await engine.dispose()

        asyncio.run(execute())

    @app.task(
        name="tenderpilot.analyze_document",
        shared=False,
        ignore_result=True,
        soft_time_limit=180,
        time_limit=200,
    )
    def analyze_document() -> None:
        if not settings.ai_enabled:
            return

        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await process_analysis(async_sessionmaker(engine, expire_on_commit=False), settings)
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

    @app.task(name="tenderpilot.clean_avatars", shared=False, ignore_result=True, time_limit=300)
    def clean_avatar_objects() -> None:
        from app.accounts.avatars import available, clean_avatars

        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await clean_avatars(settings, async_sessionmaker(engine, expire_on_commit=False))
            finally:
                await engine.dispose()

        if not demo and available(settings):
            asyncio.run(execute())

    schedule = {
        "dispatch-alerts": {
            "task": "tenderpilot.dispatch_alerts",
            "schedule": ALERT_BEAT_SECONDS,
        }
    }
    if not demo:
        if settings.aws_s3_bucket and settings.aws_region:
            schedule["clean-avatars"] = {"task": "tenderpilot.clean_avatars", "schedule": 900}
        if document_acquisition_enabled(settings):
            schedule["acquire-gem-documents"] = {
                "task": "tenderpilot.acquire_gem_documents",
                "schedule": settings.gem_document_interval_seconds,
                "kwargs": {"scheduled": True},
                "options": {"expires": settings.gem_document_interval_seconds},
            }
        schedule["extract-document"] = {
            "task": "tenderpilot.process_document",
            "schedule": settings.document_extraction_interval_seconds,
        }
        if settings.rag_enabled and settings.embedding_available:
            schedule["index-document"] = {
                "task": "tenderpilot.index_document",
                "schedule": settings.document_index_interval_seconds,
            }
        if settings.ai_enabled:
            schedule["analyze-document"] = {
                "task": "tenderpilot.analyze_document",
                "schedule": 30,
            }
    if settings.fetch_data and settings.gem_sync_interval_seconds:
        if settings.gem_live_authorized:
            schedule["sync-gem"] = {
                "task": "tenderpilot.sync_gem",
                "schedule": max(60, settings.gem_sync_interval_seconds),
            }
        elif settings.gem_snapshot_path is not None:
            schedule["ingest-gem-snapshot"] = {
                "task": "tenderpilot.ingest_gem_snapshot",
                "schedule": settings.gem_sync_interval_seconds,
            }
    app.conf.beat_schedule = schedule

    return app


celery_app = create_celery(Settings())
