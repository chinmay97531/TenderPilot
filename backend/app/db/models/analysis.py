from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class TenderAnalysis(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "tender_analyses"
    __table_args__ = (
        UniqueConstraint("tender_id", "fingerprint"),
        Index("ix_tender_analyses_queue", "status", "available_at"),
        Index("ix_tender_analyses_history", "tender_id", "created_at"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'partial', 'failed', 'stale')",
            name="status",
        ),
    )

    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(140))
    prompt_version: Mapped[str] = mapped_column(String(60))
    schema_version: Mapped[str] = mapped_column(String(20))
    source_versions: Mapped[list[str]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    input_tokens: Mapped[int] = mapped_column(server_default="0")
    output_tokens: Mapped[int] = mapped_column(server_default="0")
    cached_tokens: Mapped[int] = mapped_column(server_default="0")
    reserved_input: Mapped[int] = mapped_column(server_default="0")
    reserved_output: Mapped[int] = mapped_column(server_default="0")
    requests: Mapped[int] = mapped_column(server_default="0")
    reuse_count: Mapped[int] = mapped_column(server_default="0")
    citation_failures: Mapped[int] = mapped_column(server_default="0")
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim: Mapped[UUID | None]
    error_code: Mapped[str | None] = mapped_column(String(60))
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
