from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey


class User(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'admin')", name="role"),
        CheckConstraint(
            "account_type IN ('individual', 'owner', 'representative')", name="account_type"
        ),
        CheckConstraint("status IN ('active', 'disabled')", name="status"),
        CheckConstraint(
            "(avatar_object_key IS NULL AND avatar_source IS NULL) OR "
            "(avatar_object_key IS NOT NULL AND avatar_source IS NOT NULL "
            "AND avatar_source IN ('google', 'custom'))",
            name="avatar_reference",
        ),
    )

    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    google_subject: Mapped[str | None] = mapped_column(String(255), unique=True)
    avatar_object_key: Mapped[str | None] = mapped_column(String(96), unique=True)
    avatar_source: Mapped[str | None] = mapped_column(String(6))
    avatar_google_checked: Mapped[bool] = mapped_column(server_default=false())
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(12), server_default="user")
    account_type: Mapped[str] = mapped_column(String(20), server_default="individual")
    status: Mapped[str] = mapped_column(String(12), server_default="active")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def google_linked(self) -> bool:
        return self.google_subject is not None


class AvatarCleanup(Base):
    __tablename__ = "avatar_cleanup"

    object_key: Mapped[str] = mapped_column(String(96), primary_key=True)
    not_before: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class UserSession(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "user_sessions"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UsedRefresh(Base):
    __tablename__ = "used_refresh_tokens"

    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)


class AccountToken(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "account_tokens"
    __table_args__ = (
        CheckConstraint("kind IN ('verify', 'reset')", name="kind"),
        UniqueConstraint("user_id", "kind"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BusinessProfile(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "business_profiles"
    __table_args__ = (CheckConstraint("version > 0", name="positive_version"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    version: Mapped[int] = mapped_column(server_default="1")
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SavedTender(CreatedAt, Base):
    __tablename__ = "saved_tenders"
    __table_args__ = (Index("ix_saved_tenders_user_created", "user_id", "created_at"),)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tender_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), primary_key=True
    )


class ViewedTender(Base):
    __tablename__ = "viewed_tenders"
    __table_args__ = (Index("ix_viewed_tenders_user_viewed", "user_id", "viewed_at"),)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tender_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), primary_key=True
    )
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EligibilityRelease(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "eligibility_releases"
    __table_args__ = (UniqueConstraint("tender_id", "revision"),)

    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    analysis_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tender_analyses.id", ondelete="RESTRICT")
    )
    revision: Mapped[int]
    source_fingerprint: Mapped[str] = mapped_column(String(64))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB)


class EligibilityAssessment(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "eligibility_assessments"
    __table_args__ = (
        UniqueConstraint("profile_id", "tender_id", "fingerprint"),
        Index("ix_eligibility_assessments_profile_created", "profile_id", "created_at"),
    )

    profile_id: Mapped[UUID] = mapped_column(ForeignKey("business_profiles.id", ondelete="CASCADE"))
    tender_id: Mapped[UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    release_id: Mapped[UUID] = mapped_column(
        ForeignKey("eligibility_releases.id", ondelete="CASCADE")
    )
    profile_version: Mapped[int]
    rules_version: Mapped[str] = mapped_column(String(24))
    fingerprint: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)


class ChecklistProgress(Base):
    __tablename__ = "checklist_progress"

    assessment_id: Mapped[UUID] = mapped_column(
        ForeignKey("eligibility_assessments.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    status: Mapped[str] = mapped_column(String(24))
    notes: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
