from celery import Celery

from app.core.config import Settings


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

    @app.task(name="tenderpilot.probe")
    def probe() -> dict[str, str]:
        return {"status": "ok"}

    return app


celery_app = create_celery(Settings())
