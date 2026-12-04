from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class DocumentChunk(CreatedAt, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("version_id", "ordinal"),
        Index("ix_document_chunks_search", "search_vector", postgresql_using="gin"),
        Index("ix_document_chunks_version_digest", "version_id", "digest"),
        CheckConstraint(
            "page_start > 0 AND page_end >= page_start AND tokens > 0", name="valid_range"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"))
    ordinal: Mapped[int]
    section: Mapped[str] = mapped_column(String(160))
    page_start: Mapped[int]
    page_end: Mapped[int]
    kind: Mapped[str] = mapped_column(String(8))
    content: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str] = mapped_column(Text)
    digest: Mapped[str] = mapped_column(String(64))
    tokens: Mapped[int]
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', section || ' ' || normalized)", persisted=True)
    )


class ChunkEmbedding(CreatedAt, Base):
    __tablename__ = "chunk_embeddings"
    __table_args__ = (
        CheckConstraint(
            "dimensions BETWEEN 1 AND 3072 AND vector_dims(embedding) = dimensions",
            name="matching_dimensions",
        ),
    )
    chunk_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    profile: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(150))
    dimensions: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector())


class IndexJob(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "document_index_jobs"
    __table_args__ = (
        Index("ix_document_index_jobs_queue", "profile", "status", "available_at"),
        Index("ix_document_index_jobs_lease", "profile", "status", "lease_until"),
        CheckConstraint(
            "status IN ('queued','chunking','embedding','ready','failed')", name="valid_status"
        ),
        CheckConstraint(
            "chunk_count >= embedded_count AND embedded_count >= 0", name="valid_progress"
        ),
    )
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), unique=True
    )
    profile: Mapped[str] = mapped_column(String(64))
    layout: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), server_default="queued")
    chunk_count: Mapped[int] = mapped_column(server_default="0")
    embedded_count: Mapped[int] = mapped_column(server_default="0")
    chunks_built: Mapped[bool] = mapped_column(server_default="false")
    attempts: Mapped[int] = mapped_column(server_default="0")
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim: Mapped[UUID | None]
    error_code: Mapped[str | None] = mapped_column(String(40))
