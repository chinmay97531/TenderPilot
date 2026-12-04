"""Contracts shared by procurement sources and the ingestion service."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

TenderStatus = Literal["open", "closed", "cancelled", "unknown"]
TenderType = Literal["bid", "reverse_auction"]


class NormalizedTender(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=32)
    external_id: str = Field(min_length=1, max_length=180)
    reference_number: str = Field(min_length=1, max_length=180)
    title: str | None = Field(None, max_length=5000)
    description: str | None = Field(None, max_length=5000)
    ministry: str | None = Field(None, max_length=240)
    department: str | None = Field(None, max_length=240)
    organization: str | None = Field(None, max_length=240)
    category: str | None = Field(None, max_length=180)
    quantity: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=3)
    tender_type: TenderType | None = None
    published_on: date | None = None
    starts_at: AwareDatetime | None = None
    closes_at: AwareDatetime | None = None
    estimated_value: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=2)
    emd: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=2)
    status: TenderStatus = "unknown"
    parent_reference: str | None = Field(None, max_length=180)
    parent_provider_id: str | None = Field(None, max_length=180)
    is_boq: bool | None = None
    is_custom: bool | None = None
    is_global: bool | None = None
    is_high_value: bool | None = None
    document_url: str | None = None
    corrigendum: bool | None = None
    representation: bool | None = None
    raw_metadata: dict[str, JsonValue] = Field(default_factory=dict)


@dataclass(frozen=True)
class SourceInfo:
    code: str
    name: str
    homepage: str


@dataclass(frozen=True)
class SourceCapabilities:
    detail: bool = False
    documents: bool = False
    corrigenda: bool = False


@dataclass(frozen=True)
class SourcePage:
    records: list[object]
    offset: int
    total: int
    total_exact: bool | None
    next_page: int | None


@dataclass(frozen=True)
class CorrigendumFlags:
    corrigendum: bool
    representation: bool


class TenderSourceConnector(Protocol):
    info: SourceInfo
    capabilities: SourceCapabilities

    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, *exc: object) -> None: ...
    async def fetch_page(self, page_number: int) -> SourcePage: ...
    async def fetch_detail(self, external_id: str) -> NormalizedTender: ...
    async def fetch_document(self, external_id: str) -> bytes: ...
    async def check_corrigenda(self, external_id: str) -> CorrigendumFlags: ...
    def normalize(self, record: object) -> NormalizedTender: ...


@dataclass(frozen=True)
class ObservedPage:
    page: SourcePage
    observed_at: datetime
    page_number: int | None = None
