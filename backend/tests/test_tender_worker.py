from pathlib import Path
from uuid import UUID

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
        Settings(_env_file=None, gem_snapshot_path=snapshot, gem_sync_interval_seconds=60)
    )
    assert disabled.tasks[task_name].apply().get() == {"status": "disabled"}
    assert enabled.conf.beat_schedule["ingest-gem-snapshot"] == {
        "task": task_name,
        "schedule": 60,
    }
    assert enabled.tasks[task_name].apply().get() == {
        "job_id": str(job_id),
        "seen": 2,
        "changed": 1,
    }
