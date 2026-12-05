from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.eligibility.rules import Citation as RuleCitation

Status = Literal[
    "answered",
    "partially_answered",
    "insufficient_evidence",
    "conflicting_evidence",
    "documents_not_ready",
]
Category = Literal["findings", "requirements", "financial", "deadlines"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=800)]


class NameInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title = "Tender conversation"


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: str = Field(pattern=r"^E[1-9][0-9]?$")
    quote: str = Field(min_length=10, max_length=900)


class ProposedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selections: list[Selection] = Field(default_factory=list, max_length=10)


class Citation(BaseModel):
    id: str
    tender_id: UUID
    document_id: UUID
    version_id: UUID
    document_name: str
    document_type: str
    chunk_id: UUID
    page_start: int
    page_end: int
    passage: str
    source_ref: str


class Finding(BaseModel):
    text: str
    source: str


class Answer(BaseModel):
    answer: str
    status: Status
    findings: list[Finding] = Field(default_factory=list)
    requirements: list[Finding] = Field(default_factory=list)
    financial: list[Finding] = Field(default_factory=list)
    deadlines: list[Finding] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    follow_up: list[str] = Field(default_factory=list)
    assessment_status: str | None = None
    assessment_sources: list[RuleCitation] = Field(default_factory=list)
    preparation_status: str | None = None
    preparation_sources: list[RuleCitation] = Field(default_factory=list)


class ConversationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    tender_id: UUID
    updated_at: datetime


class MessageView(BaseModel):
    id: UUID
    question: str
    status: str
    model: str
    created_at: datetime
    answer: Answer | None = None
    error_code: str | None = None
