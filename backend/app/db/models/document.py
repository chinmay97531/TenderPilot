from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class DocumentVersion(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "sha256"),
        UniqueConstraint("document_id", "version_number"),
        Index("ix_document_versions_queue", "status", "available_at"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'partial', 'ocr_required', 'failed')",
            name="valid_status",
        ),
    )

    document_id: Mapped[UUID] = mapped_column(ForeignKey("tender_documents.id", ondelete="CASCADE"))
    version_number: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(80))
    original_filename: Mapped[str] = mapped_column(String(240))
    mime_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    page_count: Mapped[int | None]
    metadata_fields: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    max_attempts: Mapped[int]
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim: Mapped[UUID | None]
    error_code: Mapped[str | None] = mapped_column(String(48))
    extractor: Mapped[str | None] = mapped_column(String(60))


class DocumentPage(Base):
    __tablename__ = "document_pages"

    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(primary_key=True)
    original_text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(24))
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    tables: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))


class DocumentAcquisition(Base):
    __tablename__ = "document_acquisitions"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'fetching', 'stored', 'failed')", name="status"),
        Index("ix_document_acquisitions_due", "status", "available_at"),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(12), server_default="queued")
    attempts: Mapped[int] = mapped_column(server_default="0")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim: Mapped[UUID | None]
    error_code: Mapped[str | None] = mapped_column(String(48))


class DocumentAcquisitionState(Base):
    __tablename__ = "document_acquisition_state"

    source_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    next_request_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_worker_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pause_code: Mapped[str | None] = mapped_column(String(48))
    download_requests: Mapped[int] = mapped_column(BigInteger, server_default="0")
    stored_payloads: Mapped[int] = mapped_column(BigInteger, server_default="0")
    coordination: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
