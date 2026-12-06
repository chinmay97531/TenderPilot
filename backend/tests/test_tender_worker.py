from datetime import timedelta
from pathlib import Path
from threading import Event
from uuid import UUID, uuid4

import pytest
from celery.beat import Scheduler
from celery.contrib.testing.worker import start_worker
from celery.signals import task_postrun
from test_integration import isolated_settings as isolated_settings

from app.core.config import Settings
from app.services.tender_ingestion import IngestionResult
from app.workers import celery_app as worker


def test_worker_factory_keeps_snapshot_tasks_scoped_to_its_settings(monkeypatch):
    job_id = UUID("713d8616-b9fd-44ed-a9f1-563f416be2d7")
    snapshot = Path("local-data/nicsi-current.html")

    async def ingest(settings, path):
        assert path == settings.gem_snapshot_path == snapshot
        return IngestionResult(job_id=job_id, seen=2, changed=1)

    monkeypatch.setattr(worker, "ingest_gem_snapshot", ingest)
    task_name = "tenderpilot.ingest_gem_snapshot"
    disabled = worker.create_celery(Settings(_env_file=None, gem_snapshot_path=None))
    enabled = worker.create_celery(
        Settings(
            _env_file=None,
            fetch_data=True,
            gem_snapshot_path=snapshot,
            gem_sync_interval_seconds=60,
        )
    )
    assert disabled.tasks[task_name].apply().get() == {"status": "disabled"}
    configured_but_disabled = worker.create_celery(
        Settings(
            _env_file=None,
            gem_snapshot_path=snapshot,
            gem_sync_interval_seconds=60,
            gem_live_authorized=True,
        )
    )
    assert "sync-gem" not in configured_but_disabled.conf.beat_schedule
    assert configured_but_disabled.tasks["tenderpilot.sync_gem"].apply().get() == {
        "status": "disabled"
    }
    assert configured_but_disabled.tasks["tenderpilot.acquire_gem_document"].apply(
        args=["unused", "unused"]
    ).get() == {"status": "disabled"}
    assert enabled.conf.beat_schedule["ingest-gem-snapshot"] == {
        "task": task_name,
        "schedule": 60,
    }
    assert enabled.tasks[task_name].apply().get() == {
        "job_id": str(job_id),
        "seen": 2,
        "changed": 1,
    }


@pytest.mark.integration
def test_beat_dispatch_over_real_broker_survives_worker_restart(isolated_settings):
    queue = f"tenderpilot.verify.{uuid4().hex}"
    app = worker.create_celery(
        isolated_settings.model_copy(
            update={
                "celery_broker_url": isolated_settings.redis_url,
                "celery_result_backend": isolated_settings.redis_url,
                "celery_queue": queue,
            }
        )
    )
    task = app.tasks["tenderpilot.dispatch_alerts"]
    probe = app.tasks["tenderpilot.probe"]
    finished = Event()

    def observe(sender, state, **kwargs):
        if sender is task and state == "SUCCESS":
            finished.set()

    task_postrun.connect(observe, weak=False)
    try:
        with start_worker(app, perform_ping_check=False):
            assert probe.delay().get(timeout=8) == {"status": "ok"}

        # Exercise the configured 15-minute Beat entry by advancing its last-run time.
        # Start Beat while the worker is down and verify the restarted worker drains it.
        scheduler = Scheduler(app=app, lazy=True)
        scheduler.merge_inplace(app.conf.beat_schedule)
        entry = scheduler.schedule["dispatch-alerts"]
        assert entry.schedule.run_every == timedelta(minutes=15)
        entry.last_run_at = app.now() - timedelta(minutes=15, seconds=1)
        scheduler.tick()
        with start_worker(app, perform_ping_check=False):
            assert finished.wait(12), "Worker did not complete the task published by Beat"
    finally:
        task_postrun.disconnect(observe)
        app.close()
