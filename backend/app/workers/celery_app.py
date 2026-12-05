import asyncio

from celery import Celery
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.alerts.spec import ALERT_BEAT_SECONDS
from app.core.config import Settings
from app.db.session import create_database_engine
from app.services.document_jobs import process_one
from app.services.tender_ingestion import ingest_gem_snapshot


def create_celery(settings: Settings) -> Celery:
    app = Celery(
        "tenderpilot",
        broker=settings.celery_broker_url.get_secret_value(),
        backend=settings.celery_result_backend.get_secret_value(),
    )
    app.conf.update(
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

    @app.task(name="tenderpilot.dispatch_alerts", shared=False, ignore_result=True)
    def dispatch_alerts() -> None:
        from app.alerts.service import dispatch_alerts as deliver

        async def execute() -> None:
            engine = create_database_engine(settings)
            try:
                await deliver(async_sessionmaker(engine, expire_on_commit=False))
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
