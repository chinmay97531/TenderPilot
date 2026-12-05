"""Operator-reviewed preparation facts attached to a verified requirement."""

from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, Field

from app.accounts.schemas import Input
from app.eligibility.rules import Identifier, Short

PreparationCategory = Literal[
    "business_registration",
    "tax_registration",
    "financial",
    "experience",
    "technical",
    "specifications",
    "oem",
    "certification",
    "licenses",
    "emd",
    "performance_security",
    "declarations",
    "submission",
    "delivery",
    "review",
]


class RequiredDocument(Input):
    name: Short
    financial_year: int | None = Field(None, ge=1900, le=2199)
    profile_proof: (
        Literal["udyam", "dpiit", "audited_statements", "turnover_certificates"] | None
    ) = None
    expiry_required: bool = False


class FinancialTerm(Input):
    name: Short
    kind: Literal["emd", "fee", "performance_security", "bank_guarantee", "other"]
    stage: Literal["before_submission", "after_award", "conditional", "unknown"]
    treatment: Literal["expense", "refundable_deposit", "security", "unknown"]
    amount_inr: Decimal | None = Field(None, ge=0, max_digits=18, decimal_places=2)
    waived_by_requirement_exemption: bool = False


class OfficialMilestone(Input):
    name: Short
    kind: Literal[
        "pre_bid",
        "clarification",
        "document_submission",
        "emd",
        "technical_bid",
        "delivery",
        "other",
    ]
    at: AwareDatetime


class PreparationSpec(Input):
    category: PreparationCategory | None = None
    documents: list[RequiredDocument] = Field(default_factory=list, max_length=8)
    dependencies: list[Identifier] = Field(default_factory=list, max_length=8)
    financial: list[FinancialTerm] = Field(default_factory=list, max_length=4)
    milestones: list[OfficialMilestone] = Field(default_factory=list, max_length=4)


def validate_dependencies(graph: dict[str, list[str]]) -> None:
    active: set[str] = set()
    visited: set[str] = set()

    def check(node: str) -> None:
        if node not in graph or node in active:
            raise ValueError("Dependencies must reference valid tasks and cannot form a cycle")
        if node in visited:
            return
        active.add(node)
        for child in graph[node]:
            check(child)
        active.remove(node)
        visited.add(node)

    for node in graph:
        check(node)
