from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SourceRun(BaseModel):
    id: UUID
    source_key: str
    status: Literal["running", "succeeded", "failed"]
    created_at: datetime
    finished_at: datetime | None
    duration_seconds: float | None
    pages_processed: int
    records_seen: int
    records_inserted: int
    records_updated: int
    records_skipped: int
    records_failed: int
    unchanged: int | None
    duplicates: int | None
    last_successful_page: int | None
    next_page: int | None
    retry_not_before: datetime | None
    issue: Literal["rate_limited", "invalid_records", "run_error"] | None


class MonitoredSource(BaseModel):
    key: str
    name: str
    enabled: bool
    last_attempt: datetime | None
    last_success: datetime | None


class SourceMonitor(BaseModel):
    sources: list[MonitoredSource]
    runs: list[SourceRun]
    page: int
    page_size: int
    total: int
