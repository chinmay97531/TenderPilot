from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class PreparationWorkspace(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "preparation_workspaces"
    __table_args__ = (
        Index(
            "uq_active_preparation_profile_tender",
            "profile_id",
            "tender_id",
            unique=True,
            postgresql_where=text("archived_at IS NULL"),
        ),
        Index("ix_preparation_profile_updated", "profile_id", "updated_at"),
    )

    profile_id: Mapped[UUID] = mapped_column(ForeignKey("business_profiles.id", ondelete="CASCADE"))
    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    assessment_id: Mapped[UUID] = mapped_column(
        ForeignKey("local_eligibility_assessments.id", ondelete="CASCADE")
    )
    review_id: Mapped[UUID] = mapped_column(
        ForeignKey("local_requirement_revisions.id", ondelete="CASCADE")
    )
    version: Mapped[int] = mapped_column(default=1)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PreparationHistory(CreatedAt, Base):
    __tablename__ = "preparation_history"

    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("preparation_workspaces.id", ondelete="CASCADE"),
        primary_key=True,
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[UUID]
    assessment_id: Mapped[UUID]
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB)
