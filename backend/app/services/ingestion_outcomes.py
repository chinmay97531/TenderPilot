"""Per-invocation observations, separate from persistent queue totals."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Outcomes:
    completed: int = 0
    duplicates: int = 0
    retry: int = 0
    restricted: int = 0
    unavailable: int = 0
    failed: int = 0
    ocr: int = 0
    blocked: str | None = None
    errors: dict[str, int] = field(default_factory=dict)

    def record(self, status: str, code: str | None = None) -> None:
        if code:
            self.errors[code] = self.errors.get(code, 0) + 1
        if status == "stored":
            self.completed += 1
        elif status == "duplicate":
            self.duplicates += 1
        elif status == "blocked":
            self.blocked = code
        elif code == "access_restricted":
            self.restricted += 1
        elif code == "document_unavailable":
            self.unavailable += 1
        elif status == "queued":
            self.retry += 1
        else:
            self.failed += 1

    def state(self) -> str:
        if not (self.errors or self.ocr or self.blocked):
            return "ok" if self.completed or self.duplicates else "idle"
        if self.completed:
            return "partial"
        if self.blocked:
            return self.blocked
        if self.restricted:
            return "restricted"
        if self.failed or self.unavailable:
            return "failed"
        return "retry_pending" if self.retry else "ocr_required"

    def summary(self, stage: str, status: str | None = None) -> dict[str, Any]:
        return {
            "stage": stage,
            "status": status or self.state(),
            "documents": self.completed,
            **asdict(self),
        }
