from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TenderType = Literal["bid", "reverse_auction"]
TenderStatus = Literal["active", "expired", "cancelled", "unknown"]
Amount = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]


def reversed_range[T: (date, Decimal)](lower: T | None, upper: T | None) -> bool:
    return lower is not None and upper is not None and lower > upper


class TenderFilters(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    q: str | None = Field(default=None, max_length=180)
    reference: str | None = Field(default=None, max_length=180)
    state: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    organization: str | None = Field(default=None, max_length=240)
    ministry: str | None = Field(default=None, max_length=240)
    tender_type: TenderType | None = None
    is_boq: bool | None = None
    is_custom: bool | None = None
    department: str | None = Field(default=None, max_length=240)
    category: str | None = Field(default=None, max_length=180)
    source: str | None = Field(default=None, max_length=32)
    status: TenderStatus | None = None
    min_value: Amount | None = None
    max_value: Amount | None = None
    min_emd: Amount | None = None
    max_emd: Amount | None = None
    imported_from: date | None = None
    imported_to: date | None = None
    published_from: date | None = None
    published_to: date | None = None
    closing_from: date | None = None
    closing_to: date | None = None
    msme_exemption: bool | None = None
    sort: Literal["closing", "recent", "imported", "observed", "value"] = "closing"
    page: int = Field(1, ge=1, le=5000)
    page_size: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def validate_ranges(self) -> Self:
        if (
            reversed_range(self.min_value, self.max_value)
            or reversed_range(self.min_emd, self.max_emd)
            or reversed_range(self.imported_from, self.imported_to)
            or reversed_range(self.published_from, self.published_to)
            or reversed_range(self.closing_from, self.closing_to)
        ):
            raise ValueError("The start of a range must be before or equal to its end")
        return self


class TenderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reference_number: str
    title: str
    organization: str | None
    ministry: str | None
    tender_type: TenderType | None
    quantity: Decimal | None
    parent_reference: str | None
    starts_at: datetime | None
    is_boq: bool | None
    is_custom: bool | None
    is_global: bool | None
    is_high_value: bool | None
    starts_on: date | None
    official_url: str
    department: str | None
    state: str | None
    city: str | None
    category: str | None
    estimated_value: Decimal | None
    emd: Decimal | None
    published_on: date | None
    closes_at: datetime | None
    status: TenderStatus
    msme_exemption: bool | None
    source_key: str
    source_name: str


class TenderPage(BaseModel):
    items: list[TenderSummary]
    total: int
    page: int
    page_size: int


class PublicDocument(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    url: str


class LinkedDocument(PublicDocument):
    processing_status: Literal["linked"]


class PublicCorrigendum(PublicDocument):
    published_on: date | None


class TenderRelation(BaseModel):
    id: UUID
    reference_number: str


class TenderDetail(TenderSummary):
    parent_provider_id: str | None = None
    parent: TenderRelation | None = None
    reverse_auctions: list[TenderRelation] = Field(default_factory=list)
    external_id: str
    description: str | None
    listing_url: str
    last_synced_at: datetime
    documents: list[LinkedDocument]
    corrigenda: list[PublicCorrigendum]


class CatalogCount(BaseModel):
    label: str
    count: int


class SourceFreshness(BaseModel):
    source: str
    total: int
    active: int
    documented_notices: int
    stale_after_hours: int
    repeated_failures: bool
    oldest_observation: datetime | None
    latest_observation: datetime | None
    latest_public_sync: datetime | None
    attempt_overdue: bool
    last_attempt: datetime | None
    last_success: datetime | None
    last_document_processed: datetime | None
    status: Literal["succeeded", "running", "failed", "unknown", "partial"]
    stale: bool


class CatalogOverview(BaseModel):
    freshness: list[SourceFreshness] = Field(default_factory=list)
    total: int
    bids: int
    reverse_auctions: int
    upcoming_deadlines: int
    boq: int
    custom: int
    sources: list[CatalogCount]
    ministries: list[CatalogCount]
    departments: list[CatalogCount]
    categories: list[CatalogCount]
    recent: list[TenderSummary]
