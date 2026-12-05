from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class RequirementRevision(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "local_requirement_revisions"
    __table_args__ = (
        UniqueConstraint("tender_id", "revision"),
        CheckConstraint("stage IN ('extracted','reviewed')", name="valid_stage"),
    )

    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    reviewer_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    revision: Mapped[int]
    stage: Mapped[str] = mapped_column(String(12))
    source_fingerprint: Mapped[str] = mapped_column(String(64))
    contents: Mapped[dict[str, Any]] = mapped_column(JSONB)


class LocalAssessment(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "local_eligibility_assessments"
    __table_args__ = (
        UniqueConstraint("profile_id", "fingerprint"),
        Index("ix_local_assessment_profile_tender_time", "profile_id", "tender_id", "created_at"),
    )

    profile_id: Mapped[UUID] = mapped_column(ForeignKey("business_profiles.id", ondelete="CASCADE"))
    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    review_id: Mapped[UUID] = mapped_column(
        ForeignKey("local_requirement_revisions.id", ondelete="CASCADE")
    )
    profile_version: Mapped[int]
    rules_version: Mapped[str] = mapped_column(String(30))
    fingerprint: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
