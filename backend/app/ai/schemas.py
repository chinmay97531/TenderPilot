"""Model output, persisted evidence and the private API contract."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "overview", "eligibility", "financial", "documents", "technical", "exemptions", "dates", "risks"
]
CATEGORIES: tuple[Category, ...] = (
    "overview",
    "eligibility",
    "financial",
    "documents",
    "technical",
    "exemptions",
    "dates",
    "risks",
)
FindingState = Literal[
    "found", "unclear", "conflicting", "not_found", "incomplete_source", "not_applicable"
]
Stage = Literal[
    "not_requested", "blocked", "queued", "processing", "completed", "partial", "failed", "stale"
]


class ModelFinding(BaseModel):
    """The model selects evidence and labels. Material details must occur in its quote."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: Category
    key: str = Field(min_length=1, max_length=70, pattern=r"^[a-z][a-z0-9_]*$")
    source: int = Field(ge=1)
    quote: str = Field(min_length=12, max_length=1000)
    value: str | None = Field(None, max_length=240)
    condition: str | None = Field(None, max_length=500)
    entity: str | None = Field(None, max_length=150)
    unit: str | None = Field(None, max_length=40)
    period: str | None = Field(None, max_length=120)
    item: str | None = Field(None, max_length=150)
    supporting_document: str | None = Field(None, max_length=180)
    classification: Literal["mandatory", "conditional", "optional", "unspecified"] = "unspecified"
    exemption: Literal["available", "unavailable", "conditional", "unclear"] | None = None


class BatchFindings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[ModelFinding] = Field(max_length=45)


class Citation(BaseModel):
    tender_id: UUID
    document_id: UUID
    version_id: UUID
    version_number: int
    page: int
    table: int | None = None
    section: str | None = None
    quote: str


class Finding(BaseModel):
    category: Category
    key: str
    statement: str
    value: str | None
    condition: str | None
    entity: str | None
    unit: str | None
    period: str | None
    item: str | None
    supporting_document: str | None
    classification: str
    exemption: str | None
    amount_inr: Decimal | None = None
    percentage: Decimal | None = None
    calendar_date: str | None = None
    status: FindingState = "found"
    listing_value: str | None = None
    severity: Literal["high", "review"] | None = None
    citations: list[Citation]


class RoadmapStep(BaseModel):
    title: str
    guidance: str
    prerequisites: list[str] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    deadline: str | None = None
    tender_specific: bool = False
    citations: list[Citation] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    short_summary: str | None
    summary_citations: list[Citation]
    findings: list[Finding]
    coverage: dict[Category, FindingState]
    roadmap: list[RoadmapStep]
    complexity: str
    warnings: list[str]
    pages_included: int
    pages_available: int
    pages_omitted: list[str]
    invalid_findings: int


class AnalysisInfo(BaseModel):
    id: UUID
    status: Stage
    provider: str
    model: str
    created_at: datetime
    finished_at: datetime | None
    error_code: str | None
    source_versions: list[UUID]
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    requests: int
    estimated_cost: Decimal | None
    duration_seconds: float | None
    reuse_count: int
    result: AnalysisResult | None = None


class AnalysisOverview(BaseModel):
    status: Stage
    reason: str | None = None
    current: AnalysisInfo | None = None
    history: list[AnalysisInfo] = Field(default_factory=list)
    has_more: bool = False


class UsageMetrics(BaseModel):
    total: int
    queued: int
    processing: int
    completed: int
    partial: int
    failed: int
    stale: int
    reuse_count: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    requests: int
    citation_failures: int
    estimated_cost: Decimal | None
    average_seconds: float | None
    models: dict[str, int]
