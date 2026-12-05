"""A typed, declarative language for reviewed tender rules."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.accounts.schemas import Input

Operator = Literal[
    "equals",
    "not_equals",
    "gt",
    "gte",
    "lt",
    "lte",
    "between",
    "in",
    "contains",
    "exists",
    "valid_on_date",
    "all_of",
    "any_of",
    "conditional",
    "manual",
]
Scalar = bool | str | Decimal | int
FieldName = Literal[
    "business_type",
    "pan",
    "gst",
    "udyam",
    "gem_seller",
    "dpiit",
    "udyam_proof",
    "dpiit_proof",
    "emd_budget",
    "turnover_average",
    "turnover_minimum",
    "net_worth",
    "working_capital",
    "established_on",
    "completed_projects",
    "delivery_locations",
    "relevant_years",
    "operation_years",
    "certification",
    "oem",
    "authorized_reseller",
    "products",
    "services",
    "government_contracts",
    "private_contracts",
    "audited_statements",
    "turnover_certificates",
]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Category = Literal[
    "registrations", "financial", "experience", "certification", "documents", "technical", "review"
]
Classification = Literal["mandatory", "optional", "conditional"]

MONEY_FIELDS = frozenset(
    {"emd_budget", "turnover_average", "turnover_minimum", "net_worth", "working_capital"}
)
NUMBER_FIELDS = MONEY_FIELDS | frozenset(
    {
        "relevant_years",
        "operation_years",
        "government_contracts",
        "private_contracts",
        "completed_projects",
    }
)
COMPARISONS = frozenset({"gt", "gte", "lt", "lte", "between"})
Unit = Literal["INR", "lakh", "crore", "years", "count"]


def numeric_threshold(value: Scalar, unit: Unit | None) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("A numeric threshold is required")
    number = Decimal(value)
    if not number.is_finite() or number < 0 or number > 10**18:
        raise ValueError("Threshold must be finite, nonnegative and within range")
    return number * {"lakh": 100_000, "crore": 10_000_000}.get(unit or "", 1)


class Expression(Input):
    op: Operator
    field: FieldName | None = None
    value: Scalar | list[Short] | None = None
    children: list["Expression"] = Field(default_factory=list, max_length=8)
    years: list[int] = Field(default_factory=list, max_length=10)
    certification_kind: Short | None = None
    scope: Short | None = None
    as_of: date | None = None
    period_start: date | None = None
    unit: Unit | None = None

    @model_validator(mode="after")
    def validate_structure(self) -> "Expression":
        if self.op in {"all_of", "any_of", "conditional"}:
            minimum = 2 if self.op == "conditional" else 1
            if self.field or self.value is not None or len(self.children) < minimum:
                raise ValueError("Composite operators require child expressions")
            if self.op == "conditional" and len(self.children) != 2:
                raise ValueError("Conditional rules require exactly a condition and an obligation")
        elif self.op != "manual" and (not self.field or self.children):
            raise ValueError("A comparison requires one profile field")
        if self.unit in {"INR", "lakh", "crore"} and self.field not in MONEY_FIELDS:
            raise ValueError("Currency units require a monetary profile field")
        if self.period_start and (
            self.field != "completed_projects" or self.as_of and self.period_start > self.as_of
        ):
            raise ValueError("A project period must be ordered")
        typed = self.op in COMPARISONS or (
            self.op in {"equals", "not_equals"}
            and (self.field in NUMBER_FIELDS or self.field == "established_on")
        )
        if typed:
            if self.field not in NUMBER_FIELDS and self.field != "established_on":
                raise ValueError("Ordered comparison requires a number or date")
            operands = self.value if isinstance(self.value, list) else [self.value]
            if len(operands) != (2 if self.op == "between" else 1) or None in operands:
                raise ValueError("Provide the required comparison bounds")
            try:
                if self.field == "established_on":
                    bounds = [
                        Decimal(date.fromisoformat(str(item)).toordinal()) for item in operands
                    ]
                else:
                    bounds = [
                        numeric_threshold(item, self.unit) for item in operands if item is not None
                    ]
            except (ArithmeticError, ValueError):
                raise ValueError("Invalid comparison threshold") from None
            if len(bounds) == 2 and bounds[0] > bounds[1]:
                raise ValueError("Lower bound must precede upper bound")
        if self.op == "in" and not isinstance(self.value, list):
            raise ValueError("Membership rules require an explicit list")
        if self.op in {"equals", "not_equals", "contains"} and (
            self.value is None or isinstance(self.value, list)
        ):
            raise ValueError("A comparison value is required")
        if self.op == "valid_on_date" and (
            self.field != "certification" or not self.certification_kind
        ):
            raise ValueError("A valid-on-date comparison requires a certificate kind")
        if self.years and (
            self.field not in {"turnover_average", "turnover_minimum"}
            or len(set(self.years)) != len(self.years)
            or any(not 1900 <= year <= 2199 for year in self.years)
        ):
            raise ValueError("Use distinct April–March financial years")
        return self


class Citation(Input):
    title: Short
    url: str = Field(
        pattern=r"^(https://[a-zA-Z0-9]|/development/tenders/[0-9a-f-]{36}/documents/"
        r"[0-9a-f-]{36}/[0-9a-f-]{36}\?page=[1-9][0-9]*$)",
        max_length=1500,
    )
    page: int = Field(ge=1, le=1000)
    quote: str = Field(min_length=8, max_length=900)


class Rule(Input):
    id: Identifier
    title: Short
    category: Category
    classification: Classification
    expression: Expression
    evidence: list[Citation] = Field(min_length=1, max_length=6)
    source_status: Literal["confirmed", "incomplete", "conflict"] = "confirmed"
    exemption: Expression | None = None
    exemption_label: Short | None = None
    exemption_evidence: list[Citation] = Field(default_factory=list, max_length=6)
    documents: list[Short] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def supported_conditions(self) -> "Rule":
        if self.exemption and (not self.exemption_evidence or not self.exemption_label):
            raise ValueError("An exemption requires a cited rule and an explanation")
        if self.classification == "conditional" and self.expression.op not in {
            "conditional",
            "manual",
        }:
            raise ValueError("A conditional requirement needs an explicit applicability rule")
        return self


class RuleSet(Input):
    rules: list[Rule] = Field(min_length=1, max_length=100)
    complete: bool = False
    notes: str | None = Field(None, max_length=600)

    @model_validator(mode="after")
    def unique_rules(self) -> "RuleSet":
        if len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("Rule IDs must be unique")
        return self


RequirementStatus = Literal[
    "satisfied",
    "not_satisfied",
    "information_required",
    "conditional",
    "exempted",
    "not_applicable",
    "manual_review_required",
    "source_incomplete",
    "source_conflict",
]
Overall = Literal[
    "potentially_eligible",
    "requirements_not_met",
    "more_information_required",
    "manual_review_required",
    "assessment_unavailable",
]
PreparationStatus = Literal[
    "not_started", "in_progress", "available", "needs_verification", "not_applicable"
]
ActionCategory = Literal[
    "mandatory_requirement",
    "missing_profile_information",
    "verification_required",
    "optional_preparation",
]


class Finding(Input):
    id: Identifier
    title: Short
    category: Category
    classification: Classification
    status: RequirementStatus
    operator: Operator
    required: str | None
    declared: str | None
    explanation: str
    next_action: str
    action_category: ActionCategory | None = None
    missing_information: str | None = None
    resolvable: bool | None = None
    exemption: Short | None = None
    evidence: list[Citation]
    self_declared: bool = True


class ChecklistItem(Input):
    id: str
    title: Short
    requirement_id: Identifier
    classification: Classification
    applicability: RequirementStatus
    exemption: Short | None = None
    evidence: list[Citation]
    status: PreparationStatus = "not_started"
    notes: str | None = None


class RoadmapStep(Input):
    title: Short
    description: str
    priority: Literal["required", "review", "general"]
    requirement_id: Identifier | None = None
    prerequisites: list[Identifier] = Field(default_factory=list)
    deadline: date | None = None
    evidence: list[Citation] = Field(default_factory=list)
    completion: PreparationStatus = "not_started"


class Result(Input):
    overall: Overall
    explanation: str
    findings: list[Finding]
    checklist: list[ChecklistItem]
    roadmap: list[RoadmapStep]
    counts: dict[str, int]


class ChecklistUpdate(Input):
    status: PreparationStatus
    notes: str | None = Field(None, max_length=500)
