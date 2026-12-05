"""Build and evaluate a preparation plan without model calls."""

from datetime import datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from app.accounts.profile import ProfileData, Status
from app.ai.repository import digest
from app.eligibility.local_assessment import Snapshot
from app.eligibility.private_review import Contents
from app.eligibility.rules import numeric_threshold
from app.preparation.schemas import (
    Document,
    Finance,
    Milestone,
    Obligation,
    Plan,
    Readiness,
    ReadinessStatus,
    Task,
    TaskStatus,
    TaskView,
)
from app.preparation.spec import PreparationCategory, PreparationSpec, RequiredDocument
from app.repositories.tenders import IST

CATEGORY: dict[str, PreparationCategory] = {
    "registrations": "business_registration",
    "financial": "financial",
    "experience": "experience",
    "certification": "certification",
    "documents": "declarations",
    "technical": "technical",
}
REVIEW_STATUSES = {"conditional", "manual_review_required", "source_conflict", "source_incomplete"}
WAIVED = {"exempt", "not_applicable"}


def document_key(spec: RequiredDocument) -> str:
    return uuid5(
        NAMESPACE_URL, f"tenderpilot/document/{spec.name.casefold()}/{spec.financial_year}"
    ).hex


def declared_document(spec: RequiredDocument, data: ProfileData, task_id: str) -> Document:
    state: Status = "unknown"
    expiry = None
    if spec.profile_proof in {"udyam", "dpiit"}:
        row = next((row for row in data.registrations if row.kind == spec.profile_proof), None)
        if row:
            state, expiry = row.supporting_document, row.expires_on
    elif spec.financial_year is None and spec.profile_proof == "audited_statements":
        state = data.financials.audited_statements
    elif spec.financial_year is None and spec.profile_proof == "turnover_certificates":
        state = data.financials.turnover_certificates
    return Document(
        id=document_key(spec),
        title=spec.name,
        spec=spec,
        task_ids=[task_id],
        expiry=expiry,
        availability="available"
        if state == "available"
        else "missing"
        if state in {"not_available", "expired"}
        else "unknown",
    )


def make_plan(
    contents: Contents,
    assessment: Snapshot,
    profile: ProfileData,
    revision: int,
    assessed_at: datetime,
    *,
    title: str,
    reference: str | None,
    deadline: datetime | None,
) -> Plan:
    found = {finding.id: finding for finding in assessment.result.findings}
    result = Plan(
        title=title,
        reference=reference,
        profile_name=profile.business.name,
        profile_structure=profile.business.business_type,
        first_time_bidder=assessment.first_time_bidder,
        assessment_status=assessment.result.overall,
        assessed_at=assessed_at,
        coverage_complete=assessment.coverage.complete,
        conflicts=assessment.coverage.conflicts,
        deadline=deadline,
        working_capital_inr=profile.financials.working_capital_inr,
    )
    if deadline:
        result.milestones.append(
            Milestone(
                id="submission",
                title="Bid submission deadline",
                kind="submission",
                at=deadline,
                official=True,
            )
        )
    documents: dict[str, Document] = {}
    versions: set[UUID] = set()
    for item in contents.items:
        rule, finding = item.rule, found.get(item.id)
        if item.state != "verified" or rule is None or finding is None:
            continue
        spec = item.preparation or PreparationSpec()
        task_id = "rule-" + item.id
        category = spec.category or CATEGORY.get(rule.category, "review")
        if not spec.category:
            by_field: dict[str, PreparationCategory] = {
                "gst": "tax_registration",
                "emd_budget": "emd",
                "oem": "oem",
                "authorized_reseller": "oem",
                "delivery_locations": "delivery",
            }
            category = by_field.get(rule.expression.field or "", category)
        required = {document_key(doc): doc for doc in spec.documents}
        for name in rule.documents:
            if not any(doc.name.casefold() == name.casefold() for doc in required.values()):
                entry = RequiredDocument(name=name)
                required[document_key(entry)] = entry
        task_docs = []
        for doc in required.values():
            tracked = declared_document(doc, profile, task_id)
            if tracked.id in documents:
                current = documents[tracked.id]
                current.task_ids.append(task_id)
                if doc.expiry_required:
                    current.spec.expiry_required = True
                if tracked.availability != current.availability:
                    current.availability = "unknown"
            else:
                documents[tracked.id] = tracked
            task_docs.append(tracked.id)
        intent = digest(
            (
                rule.model_dump(mode="json"),
                spec.model_dump(mode="json"),
                finding.status,
                finding.exemption,
                sorted(task_docs),
                deadline,
            )
        )
        result.tasks.append(
            Task(
                id=task_id,
                requirement_id=item.id,
                revision=revision,
                title=rule.title,
                description=finding.required or finding.explanation,
                next_action=finding.next_action,
                category=category,
                classification=rule.classification,
                eligibility_status=finding.status,
                citations=finding.evidence,
                exemption=finding.exemption if finding.status == "exempted" else None,
                dependencies=["rule-" + dependency for dependency in spec.dependencies],
                document_ids=task_docs,
                deadline=deadline,
                material=intent,
            )
        )
        versions.update(source.version_id for source in item.sources + item.exemption_sources)
        for term in spec.financial:
            result.obligations.append(
                Obligation(
                    **term.model_dump(),
                    task_id=task_id,
                    citations=finding.evidence,
                    exempt=(
                        finding.status == "not_applicable"
                        or finding.status == "exempted"
                        and term.waived_by_requirement_exemption
                    ),
                )
            )
        expression = rule.expression
        if not spec.financial and expression.field == "emd_budget":
            threshold = (
                numeric_threshold(expression.value, expression.unit)
                if expression.op == "equals"
                and expression.value is not None
                and not isinstance(expression.value, list)
                else None
            )
            result.obligations.append(
                Obligation(
                    task_id=task_id,
                    name="Earnest money deposit",
                    kind="emd",
                    stage="unknown",
                    treatment="unknown",
                    amount_inr=threshold,
                    treatment_note="Check the cited notice for amount, timing and refund terms.",
                    citations=finding.evidence,
                    exempt=finding.status in {"exempted", "not_applicable"},
                )
            )
        for index, milestone in enumerate(spec.milestones):
            result.milestones.append(
                Milestone(
                    id=f"{task_id}-date-{index}",
                    title=milestone.name,
                    kind=milestone.kind,
                    at=milestone.at,
                    official=True,
                    citations=rule.evidence,
                )
            )
    result.documents = list(documents.values())
    result.source_versions = sorted(versions)
    return result


def reconcile(previous: Plan, current: Plan) -> Plan:
    old = {task.id: task for task in previous.tasks if task.change != "superseded"}
    changed: set[str] = set()
    for task in current.tasks:
        prior = old.pop(task.id, None)
        if prior is None:
            continue
        task.notes = prior.notes
        if task.material == prior.material:
            task.state = prior.state
            task.change = "unchanged"
        else:
            task.state = "needs_verification"
            task.change = "modified"
            changed.add(task.id)
    custom = [task for task in old.values() if task.requirement_id is None]
    removed = [task for task in old.values() if task.requirement_id is not None]
    current.tasks.extend(custom)
    current.tasks.extend(task.model_copy(update={"change": "superseded"}) for task in removed)
    prior_documents = {doc.id: doc for doc in previous.documents}
    for document in current.documents:
        prior_doc = prior_documents.get(document.id)
        if not prior_doc:
            continue
        document.notes = prior_doc.notes
        document.expiry = prior_doc.expiry
        document.availability = prior_doc.availability
        document.status = prior_doc.status
        document.self_checked = (
            prior_doc.self_checked
            and document.spec == prior_doc.spec
            and set(document.task_ids) == set(prior_doc.task_ids)
            and not changed.intersection(document.task_ids)
        )
    current.milestones.extend(item for item in previous.milestones if not item.official)
    if previous.estimate_overridden:
        current.working_capital_inr = previous.working_capital_inr
        current.estimate_overridden = True
    return current


def financial_summary(plan: Plan) -> Finance:
    buckets: dict[tuple[str, str, str], list[Obligation]] = {}
    for term in plan.obligations:
        if not term.exempt:
            buckets.setdefault((term.kind, term.stage, term.name.casefold()), []).append(term)

    totals = {"expense": Decimal(0), "refundable_deposit": Decimal(0)}
    unknown = conditional = 0
    for terms in buckets.values():
        term = terms[0]
        if term.stage == "conditional":
            conditional += 1
        conflicting = len({(row.amount_inr, row.treatment) for row in terms}) > 1
        if (
            conflicting
            or term.amount_inr is None
            or term.stage == "unknown"
            or term.treatment == "unknown"
        ):
            unknown += 1
        elif term.stage == "before_submission" and term.treatment in totals:
            totals[term.treatment] += term.amount_inr
    return Finance(
        obligations=plan.obligations,
        upfront_expenses_inr=totals["expense"],
        upfront_refundable_inr=totals["refundable_deposit"],
        conditional=conditional,
        unknown=unknown,
        working_capital_inr=plan.working_capital_inr,
    )


def evaluate_tasks(plan: Plan, now: datetime) -> list[TaskView]:
    tasks = {task.id: task for task in plan.tasks if task.change != "superseded"}
    documents = {doc.id: doc for doc in plan.documents}
    checked: dict[str, TaskView] = {}
    today = now.astimezone(IST).date()
    uncertain_finance = {
        term.task_id
        for term in plan.obligations
        if not term.exempt
        and (term.amount_inr is None or term.stage == "unknown" or term.treatment == "unknown")
    }

    def evaluate(task: Task) -> TaskView:
        if task.id in checked:
            return checked[task.id]
        status: TaskStatus
        blockers = []
        if task.eligibility_status == "exempted":
            status = "exempt"
        elif task.eligibility_status == "not_applicable":
            status = "not_applicable"
        else:
            status = task.state
            for dependency in task.dependencies:
                prerequisite = tasks.get(dependency)
                if prerequisite is None:
                    blockers.append(
                        "A prerequisite was superseded. Review the updated requirements."
                    )
                elif evaluate(prerequisite).status not in {"prepared", *WAIVED}:
                    blockers.append(f"Prepare {prerequisite.title} first.")
            if task.eligibility_status == "not_satisfied":
                blockers.append("The assessed requirement is unmet.")
            if blockers:
                status = "blocked"
            elif (
                task.eligibility_status in REVIEW_STATUSES
                or task.eligibility_status == "information_required"
            ):
                status = "needs_verification"
                blockers.append(task.next_action)
            if task.id in uncertain_finance:
                blockers.append(
                    "Confirm the amount, timing and treatment of the cited financial obligation."
                )
            for doc_id in task.document_ids:
                doc = documents[doc_id]
                if doc.availability != "available":
                    blockers.append(f"Availability is unconfirmed for {doc.title}.")
                elif (doc.spec.expiry_required and not doc.expiry) or (
                    doc.expiry and doc.expiry < today
                ):
                    blockers.append(f"Check current validity for {doc.title}.")
                elif doc.status != "prepared" or not doc.self_checked:
                    blockers.append(f"Review the declared evidence for {doc.title}.")
            if blockers and status == "prepared":
                status = "needs_verification"
        view = TaskView(**task.model_dump(), status=status, blockers=blockers)
        checked[task.id] = view
        return view

    return [
        evaluate(task)
        if task.id in tasks
        else TaskView(**task.model_dump(), status=task.state, blockers=[])
        for task in plan.tasks
    ]


def readiness(
    plan: Plan,
    tasks: list[TaskView],
    now: datetime,
    *,
    stale: bool,
    archived: bool,
    current_deadline: datetime | None,
) -> Readiness:
    required = [
        task
        for task in tasks
        if task.change != "superseded"
        and task.requirement_id
        and task.classification != "optional"
        and task.status not in WAIVED
    ]
    completed = sum(task.status == "prepared" for task in required)
    blockers = list(
        dict.fromkeys(f"{task.title}: {message}" for task in required for message in task.blockers)
    )
    status: ReadinessStatus
    if archived:
        status = "archived"
    elif current_deadline is not None and current_deadline <= now:
        status = "deadline_passed"
    elif stale:
        status = "eligibility_reassessment_required"
        blockers.insert(
            0, "Reassess eligibility with current evidence, then reconcile this workspace."
        )
    elif (
        not plan.coverage_complete
        or plan.conflicts
        or current_deadline is None
        or plan.assessment_status != "potentially_eligible"
    ):
        status = "verification_required"
        if not plan.coverage_complete or plan.conflicts:
            blockers.insert(0, "Tender document coverage is incomplete or conflicting.")
        if current_deadline is None:
            blockers.insert(0, "Confirm the official submission deadline.")
        if plan.assessment_status != "potentially_eligible":
            blockers.insert(0, "The current eligibility assessment has unresolved findings.")
    elif completed == len(required):
        status = "checklist_completed"
    elif any(task.status == "needs_verification" for task in required):
        status = "verification_required"
    elif any(task.status == "blocked" or task.blockers for task in required):
        status = "mandatory_items_incomplete"
    elif not any(task.state != "not_started" for task in required):
        status = "preparation_not_started"
    else:
        status = "preparation_in_progress"
    return Readiness(
        status=status, mandatory=len(required), completed=completed, blockers=blockers[:12]
    )
