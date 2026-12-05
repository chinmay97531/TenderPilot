from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.accounts.schemas import Input
from app.eligibility.rules import Citation, Classification, Overall, Short
from app.preparation.spec import FinancialTerm, PreparationCategory, RequiredDocument

TaskState = Literal["not_started", "in_progress", "prepared", "needs_verification", "blocked"]
TaskStatus = Literal[
    "not_started",
    "in_progress",
    "prepared",
    "needs_verification",
    "blocked",
    "exempt",
    "not_applicable",
]
TaskChange = Literal["added", "modified", "unchanged", "superseded"]
Availability = Literal["unknown", "missing", "available"]
DocumentState = Literal["not_started", "in_progress", "prepared"]
TaskIdentifier = Annotated[str, Field(min_length=1, max_length=80)]
ReadinessStatus = Literal[
    "preparation_not_started",
    "preparation_in_progress",
    "mandatory_items_incomplete",
    "verification_required",
    "eligibility_reassessment_required",
    "checklist_completed",
    "deadline_passed",
    "archived",
]


class Task(Input):
    id: str
    requirement_id: str | None = None
    revision: int | None = None
    title: str
    description: str
    category: PreparationCategory
    classification: Classification
    next_action: str
    eligibility_status: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    exemption: str | None = None
    document_ids: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    deadline: datetime | None = None
    state: TaskState = "not_started"
    notes: str = ""
    change: TaskChange = "added"
    material: str = ""


class Document(Input):
    id: str
    title: str
    spec: RequiredDocument
    task_ids: list[str]
    availability: Availability = "unknown"
    status: DocumentState = "not_started"
    expiry: date | None = None
    self_checked: bool = False
    notes: str = ""


class Obligation(FinancialTerm):
    task_id: str
    citations: list[Citation]
    treatment_note: str | None = None
    exempt: bool = False


class Milestone(Input):
    id: str
    title: str
    kind: str
    at: AwareDatetime
    official: bool
    citations: list[Citation] = Field(default_factory=list)


class Plan(Input):
    title: str
    reference: str | None
    profile_name: str | None
    profile_structure: str
    first_time_bidder: bool
    assessment_status: Overall
    assessed_at: datetime
    coverage_complete: bool
    conflicts: int
    deadline: datetime | None
    tasks: list[Task] = Field(default_factory=list)
    documents: list[Document] = Field(default_factory=list)
    obligations: list[Obligation] = Field(default_factory=list)
    milestones: list[Milestone] = Field(default_factory=list)
    source_versions: list[UUID] = Field(default_factory=list)
    working_capital_inr: Decimal | None = None
    estimate_overridden: bool = False


class TaskView(Task):
    status: TaskStatus
    blockers: list[str]


class Readiness(Input):
    status: ReadinessStatus
    mandatory: int
    completed: int
    blockers: list[str]


class Finance(Input):
    obligations: list[Obligation]
    upfront_expenses_inr: Decimal
    upfront_refundable_inr: Decimal
    conditional: int
    unknown: int
    working_capital_inr: Decimal | None


class WorkspaceView(Input):
    id: UUID
    tender_id: UUID
    version: int
    revision: int
    assessment_id: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    stale: bool
    current_deadline: datetime | None
    evaluated_at: datetime
    plan: Plan
    tasks: list[TaskView]
    finance: Finance
    readiness: Readiness


class Mutation(Input):
    version: int = Field(ge=1)


class TaskUpdate(Mutation):
    operation: Literal["task"]
    task_id: str = Field(min_length=1, max_length=80)
    status: TaskState
    notes: str = Field(default="", max_length=1000)
    dependencies: list[TaskIdentifier] | None = Field(None, max_length=8)


class CustomTask(Mutation):
    operation: Literal["custom"]
    title: Short
    description: str = Field(default="", max_length=500)
    category: PreparationCategory = "review"
    dependencies: list[TaskIdentifier] = Field(default_factory=list, max_length=8)


class DocumentUpdate(Mutation):
    operation: Literal["document"]
    document_id: str = Field(min_length=1, max_length=80)
    availability: Availability
    status: DocumentState
    expiry: date | None = None
    self_checked: bool = False
    notes: str = Field(default="", max_length=1000)


class Reminder(Mutation):
    operation: Literal["reminder"]
    title: Short
    at: AwareDatetime


class Estimate(Mutation):
    operation: Literal["estimate"]
    working_capital_inr: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=2)


class WorkspaceAction(Mutation):
    operation: Literal["reconcile", "archive"]
