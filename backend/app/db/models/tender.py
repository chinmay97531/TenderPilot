from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class TenderSource(CreatedAt, Base):
    __tablename__ = "tender_sources"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    homepage: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TenderCategory(UUIDPrimaryKey, Base):
    __tablename__ = "tender_categories"

    name: Mapped[str] = mapped_column(String(180), unique=True)


class Tender(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "tenders"
    __table_args__ = (
        UniqueConstraint("source_key", "external_id"),
        UniqueConstraint("source_key", "provider_external_id"),
        CheckConstraint("estimated_value >= 0", name="nonnegative_value"),
        CheckConstraint("emd >= 0", name="nonnegative_emd"),
        CheckConstraint(
            "source_status IN ('open', 'closed', 'cancelled', 'unknown')",
            name="valid_source_status",
        ),
        Index("ix_tenders_search_vector", "search_vector", postgresql_using="gin"),
        Index("ix_tenders_source_parent", "source_key", "parent_provider_id"),
        Index("ix_tenders_closing_id", "closes_at", "id"),
        Index("ix_tenders_published_id", "published_on", "id"),
    )

    source_key: Mapped[str] = mapped_column(ForeignKey("tender_sources.key"))
    category_id: Mapped[UUID | None] = mapped_column(ForeignKey("tender_categories.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(180))
    provider_external_id: Mapped[str | None] = mapped_column(String(180))
    catalog_visible: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    ministry: Mapped[str | None] = mapped_column(String(240))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    tender_type: Mapped[str | None] = mapped_column(String(20))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parent_reference: Mapped[str | None] = mapped_column(String(180))
    parent_provider_id: Mapped[str | None] = mapped_column(String(180))
    is_boq: Mapped[bool | None] = mapped_column(Boolean)
    is_custom: Mapped[bool | None] = mapped_column(Boolean)
    is_global: Mapped[bool | None] = mapped_column(Boolean)
    is_high_value: Mapped[bool | None] = mapped_column(Boolean)
    raw_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    connector_fingerprint: Mapped[str | None] = mapped_column(String(64))
    connector_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connector_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    has_corrigendum: Mapped[bool | None] = mapped_column(Boolean)
    has_representation: Mapped[bool | None] = mapped_column(Boolean)
    reference_number: Mapped[str] = mapped_column(String(180), index=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    organization: Mapped[str | None] = mapped_column(String(240))
    department: Mapped[str | None] = mapped_column(String(240))
    state: Mapped[str | None] = mapped_column(String(120), index=True)
    city: Mapped[str | None] = mapped_column(String(120))
    estimated_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    emd: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    published_on: Mapped[date | None] = mapped_column(Date)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_status: Mapped[str] = mapped_column(String(12), default="unknown")
    msme_exemption: Mapped[bool | None] = mapped_column(Boolean)
    official_url: Mapped[str] = mapped_column(Text)
    listing_url: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    source_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', reference_number || ' ' || title || ' ' ||"
            " coalesce(description, '') || ' ' || coalesce(organization, '') || ' '"
            " || coalesce(department, ''))",
            persisted=True,
        ),
    )


class TenderDocument(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "tender_documents"
    __table_args__ = (UniqueConstraint("tender_id", "url"),)

    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str] = mapped_column(Text)
    document_type: Mapped[str] = mapped_column(String(32), server_default="bid")
    assistant_searchable: Mapped[bool] = mapped_column(server_default=false())
    content_hash: Mapped[str | None] = mapped_column(String(64))
    processing_status: Mapped[str] = mapped_column(String(20), server_default="linked")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TenderCorrigendum(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "tender_corrigenda"
    __table_args__ = (UniqueConstraint("tender_id", "external_id"),)

    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(180))
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str] = mapped_column(Text)
    published_on: Mapped[date | None] = mapped_column(Date)


class TenderRevision(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "tender_revisions"

    tender_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64))
    previous_fingerprint: Mapped[str] = mapped_column(String(64))


class IngestionJob(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="valid_status"),
        Index("ix_ingestion_jobs_source_created", "source_key", "created_at"),
    )

    source_key: Mapped[str] = mapped_column(ForeignKey("tender_sources.key"))
    status: Mapped[str] = mapped_column(String(12))
    connector_checkpoint: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pages_processed: Mapped[int] = mapped_column(server_default="0")
    records_inserted: Mapped[int] = mapped_column(server_default="0")
    records_updated: Mapped[int] = mapped_column(server_default="0")
    records_skipped: Mapped[int] = mapped_column(server_default="0")
    records_failed: Mapped[int] = mapped_column(server_default="0")
    records_seen: Mapped[int] = mapped_column(default=0)
    records_changed: Mapped[int] = mapped_column(default=0)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
