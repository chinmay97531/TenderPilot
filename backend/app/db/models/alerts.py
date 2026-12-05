from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, CreatedAt, UUIDPrimaryKey

ENABLED_TYPES_DEFAULT = (
    '\'["saved_search","recommendation","deadline","deadline_changed",'
    '"corrigendum","stale_assessment","preparation","closed"]\'::jsonb'
)


class SavedSearch(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "saved_searches"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_saved_searches_user_name"),
        Index("ix_saved_searches_user_enabled", "user_id", "enabled"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    notify: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    last_matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_alert_page: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    reminder_days: Mapped[list[int]] = mapped_column(JSONB, server_default=text("'[7,3,1]'::jsonb"))
    enabled_types: Mapped[list[str]] = mapped_column(
        JSONB, server_default=text(ENABLED_TYPES_DEFAULT)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Notification(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_user_read", "user_id", "read_at"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(String(500))
    tender_id: Mapped[UUID | None] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    href: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dedup_key: Mapped[str] = mapped_column(String(200))


class AlertWatch(Base):
    __tablename__ = "alert_watches"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tender_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), primary_key=True
    )
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    corrigendum_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tender_corrigenda.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlertScanCursor(Base):
    __tablename__ = "alert_scan_cursors"

    stream: Mapped[str] = mapped_column(String(32), primary_key=True)
    after_id: Mapped[UUID]
    after_secondary_id: Mapped[UUID | None]
