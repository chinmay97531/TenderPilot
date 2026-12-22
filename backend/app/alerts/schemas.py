from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.accounts.schemas import Input
from app.alerts.spec import ALERT_TYPES, REMINDER_DAYS, SAVED_SEARCH_LIMIT
from app.schemas.tenders import TenderFilters, TenderSummary

EligibilityState = Literal["not_assessed", "current", "stale"]
PreparationState = Literal["none", "active", "needs_reconciliation"]
SavedSort = Literal["saved", "deadline", "relevance"]


class SavedTenderView(BaseModel):
    tender: TenderSummary
    saved_at: datetime
    eligibility: EligibilityState
    preparation: PreparationState
    relevance: Decimal | None = None


class PreparationSummary(BaseModel):
    tender_id: UUID
    tender_title: str
    status: Literal["active", "needs_reconciliation"]
    href: str | None


class SavedSearchView(BaseModel):
    id: UUID
    name: str
    enabled: bool
    notify: bool
    filters: TenderFilters
    last_matched_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SavedSearchWrite(Input):
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    notify: bool = True
    filters: TenderFilters

    @model_validator(mode="after")
    def has_criterion(self) -> "SavedSearchWrite":
        filters = self.filters
        if not any(
            (
                filters.q,
                filters.reference,
                filters.state,
                filters.city,
                filters.organization,
                filters.ministry,
                filters.tender_type,
                filters.department,
                filters.category,
                filters.source,
                filters.status,
                filters.min_value is not None,
                filters.max_value is not None,
                filters.min_emd is not None,
                filters.max_emd is not None,
                filters.published_from,
                filters.published_to,
                filters.closing_from,
                filters.closing_to,
                filters.msme_exemption is not None,
                filters.is_boq is not None,
                filters.is_custom is not None,
            )
        ):
            raise ValueError("Choose at least one search criterion")
        return self


class SavedSearchPatch(Input):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool | None = None
    notify: bool | None = None
    filters: TenderFilters | None = None


class NotificationView(BaseModel):
    id: UUID
    type: str
    title: str
    message: str
    tender_id: UUID | None
    href: str | None
    created_at: datetime
    read_at: datetime | None


class NotificationPreferences(Input):
    reminder_days: list[int] = Field(default_factory=lambda: list(REMINDER_DAYS))
    enabled_types: list[str] = Field(default_factory=lambda: list(ALERT_TYPES))

    @field_validator("reminder_days")
    @classmethod
    def days(cls, value: list[int]) -> list[int]:
        if not 1 <= len(value) <= 5 or any(day < 1 or day > 30 for day in value):
            raise ValueError("Choose one to five reminder days between 1 and 30")
        return sorted(set(value))

    @field_validator("enabled_types")
    @classmethod
    def types(cls, value: list[str]) -> list[str]:
        if any(item not in ALERT_TYPES for item in value):
            raise ValueError("Unknown notification type")
        return list(dict.fromkeys(value))


class UnreadCount(BaseModel):
    unread: int


SEARCH_LIMIT = SAVED_SEARCH_LIMIT
