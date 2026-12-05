"""Synthetic readiness cases with individually annotated expected outcomes."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.preparation.schemas import Document, Obligation, Plan, ReadinessStatus, Task
from app.preparation.spec import RequiredDocument

NOW = datetime(2026, 12, 5, 18, 30, tzinfo=UTC)
DEADLINE = NOW + timedelta(days=4)


def plan_for(
    *,
    tasks: list[Task] | None = None,
    documents: list[Document] | None = None,
    obligations: list[Obligation] | None = None,
    **updates: object,
) -> Plan:
    base = Plan(
        title="Synthetic supply tender",
        reference="SYN-PREP",
        profile_name=None,
        profile_structure="individual",
        first_time_bidder=True,
        assessment_status="potentially_eligible",
        assessed_at=NOW,
        coverage_complete=True,
        conflicts=0,
        deadline=DEADLINE,
        tasks=tasks if tasks is not None else [task_for()],
        documents=documents or [],
        obligations=obligations or [],
    )
    return base.model_copy(update=updates)


def task_for(id: str = "gst", **updates: object) -> Task:
    return Task(
        id=id,
        requirement_id=id,
        title=id.upper(),
        classification="mandatory",
        category="tax_registration",
        description="Review the cited requirement.",
        next_action="Check the supporting evidence.",
        eligibility_status="satisfied",
    ).model_copy(update=updates)


def document_for(**updates: object) -> Document:
    return Document(
        id="proof",
        title="Tax registration proof",
        spec=RequiredDocument(name="Tax registration proof"),
        task_ids=["gst"],
        availability="available",
        status="prepared",
        self_checked=True,
    ).model_copy(update=updates)


def funds_for(**updates: object) -> Obligation:
    return Obligation(
        name="Reviewed security",
        kind="emd",
        stage="before_submission",
        treatment="refundable_deposit",
        amount_inr=Decimal("2500.25"),
        task_id="gst",
        citations=[],
    ).model_copy(update=updates)


@dataclass(frozen=True)
class Case:
    title: str
    plan: Plan
    expected: ReadinessStatus
    stale: bool = False
    archived: bool = False
    current_deadline: datetime | None = DEADLINE


START: ReadinessStatus = "preparation_not_started"
ACTIVE: ReadinessStatus = "preparation_in_progress"
INCOMPLETE: ReadinessStatus = "mandatory_items_incomplete"
VERIFY: ReadinessStatus = "verification_required"
STALE: ReadinessStatus = "eligibility_reassessment_required"
COMPLETE: ReadinessStatus = "checklist_completed"
EXPIRED: ReadinessStatus = "deadline_passed"


def with_proof(document: Document, *, prepared: bool = True) -> Plan:
    return plan_for(
        tasks=[task_for(state="prepared" if prepared else "not_started", document_ids=["proof"])],
        documents=[document],
    )


def cases() -> list[Case]:
    done = task_for(state="prepared")
    waiver = task_for(eligibility_status="exempted")
    required = task_for("proof-dependent", state="prepared", dependencies=["gst"])
    cleared = task_for(eligibility_status="not_applicable")
    optional = task_for("optional", classification="optional", state="blocked")
    custom = task_for("custom", requirement_id=None, classification="optional", state="prepared")
    superseded = task_for("old", change="superseded", state="blocked")
    return [
        Case("first-time bidder has not started", plan_for(), START),
        Case("registered business has not started", plan_for(first_time_bidder=False), START),
        Case("one task in progress", plan_for(tasks=[task_for(state="in_progress")]), ACTIVE),
        Case("mandatory task self declared prepared", plan_for(tasks=[done]), COMPLETE),
        Case(
            "personal task cannot satisfy the reviewed task",
            plan_for(tasks=[task_for(), custom]),
            START,
        ),
        Case("optional work does not block", plan_for(tasks=[done, optional]), COMPLETE),
        Case(
            "incomplete applicable conditional task",
            plan_for(tasks=[task_for(classification="conditional", state="in_progress")]),
            ACTIVE,
        ),
        Case(
            "false condition removes the applicable obligation", plan_for(tasks=[cleared]), COMPLETE
        ),
        Case("verified exemption", plan_for(tasks=[waiver]), COMPLETE),
        Case(
            "unresolved exemption",
            plan_for(tasks=[task_for(eligibility_status="conditional", state="prepared")]),
            VERIFY,
        ),
        Case(
            "invalid exemption with unmet requirement",
            plan_for(tasks=[task_for(eligibility_status="not_satisfied", state="prepared")]),
            INCOMPLETE,
        ),
        Case(
            "unmet overall eligibility",
            plan_for(tasks=[done], assessment_status="requirements_not_met"),
            VERIFY,
        ),
        Case(
            "overall abstention",
            plan_for(tasks=[done], assessment_status="more_information_required"),
            VERIFY,
        ),
        Case(
            "overall manual review",
            plan_for(tasks=[done], assessment_status="manual_review_required"),
            VERIFY,
        ),
        Case(
            "no eligibility assessment",
            plan_for(tasks=[done], assessment_status="assessment_unavailable"),
            VERIFY,
        ),
        Case("conflicting sources", plan_for(tasks=[done], conflicts=1), VERIFY),
        Case("incomplete document set", plan_for(tasks=[done], coverage_complete=False), VERIFY),
        Case(
            "deadline not confirmed",
            plan_for(tasks=[done], deadline=None),
            VERIFY,
            current_deadline=None,
        ),
        Case(
            "deadline passed",
            plan_for(tasks=[done]),
            EXPIRED,
            current_deadline=NOW - timedelta(seconds=1),
        ),
        Case("exact deadline reached", plan_for(tasks=[done]), EXPIRED, current_deadline=NOW),
        Case(
            "expired and stale", plan_for(tasks=[done]), EXPIRED, stale=True, current_deadline=NOW
        ),
        Case(
            "deadline changed",
            plan_for(tasks=[done]),
            STALE,
            stale=True,
            current_deadline=DEADLINE + timedelta(days=1),
        ),
        Case("corrigendum or revised profile", plan_for(tasks=[done]), STALE, stale=True),
        Case("archive cannot be ready", plan_for(tasks=[done]), "archived", archived=True),
        Case("required document prepared and self-checked", with_proof(document_for()), COMPLETE),
        Case(
            "missing mandatory document", with_proof(document_for(availability="missing")), VERIFY
        ),
        Case(
            "availability declared but evidence unchecked",
            with_proof(document_for(self_checked=False)),
            VERIFY,
        ),
        Case(
            "evidence is still in progress", with_proof(document_for(status="in_progress")), VERIFY
        ),
        Case("expired mandatory proof", with_proof(document_for(expiry=date(2026, 12, 5))), VERIFY),
        Case(
            "valid through the current IST date",
            with_proof(document_for(expiry=date(2026, 12, 6))),
            COMPLETE,
        ),
        Case(
            "expiry requested but unprovided",
            with_proof(document_for(spec=RequiredDocument(name="Proof", expiry_required=True))),
            VERIFY,
        ),
        Case(
            "missing document before starting",
            with_proof(document_for(availability="unknown"), prepared=False),
            INCOMPLETE,
        ),
        Case("prerequisite incomplete", plan_for(tasks=[task_for(), required]), INCOMPLETE),
        Case("prerequisite prepared", plan_for(tasks=[done, required]), COMPLETE),
        Case("prerequisite exempt", plan_for(tasks=[waiver, required]), COMPLETE),
        Case(
            "prerequisite superseded",
            plan_for(tasks=[superseded, required.model_copy(update={"dependencies": ["old"]})]),
            INCOMPLETE,
        ),
        Case("superseded task is historical", plan_for(tasks=[done, superseded]), COMPLETE),
        Case(
            "corrected requirement needs verification",
            plan_for(tasks=[task_for(state="needs_verification", change="modified")]),
            VERIFY,
        ),
        Case(
            "verified amount and timing",
            plan_for(tasks=[done], obligations=[funds_for()]),
            COMPLETE,
        ),
        Case(
            "unknown amount prevents ready",
            plan_for(tasks=[done], obligations=[funds_for(amount_inr=None)]),
            VERIFY,
        ),
        Case(
            "unknown financial stage",
            plan_for(tasks=[done], obligations=[funds_for(stage="unknown")]),
            VERIFY,
        ),
        Case(
            "unknown refund terms",
            plan_for(tasks=[done], obligations=[funds_for(treatment="unknown")]),
            VERIFY,
        ),
        Case(
            "verified financial waiver excludes unknown amount",
            plan_for(tasks=[waiver], obligations=[funds_for(amount_inr=None, exempt=True)]),
            COMPLETE,
        ),
        Case(
            "not enough profile information",
            plan_for(tasks=[task_for(state="prepared", eligibility_status="information_required")]),
            VERIFY,
        ),
        Case(
            "technical requirement needs manual assessment",
            plan_for(
                tasks=[task_for(state="prepared", eligibility_status="manual_review_required")]
            ),
            VERIFY,
        ),
    ]
