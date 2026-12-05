from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from operator import ge, gt, le, lt
from typing import Literal

from app.accounts.profile import ProfileData, Registration, Status
from app.eligibility.rules import (
    NUMBER_FIELDS,
    ActionCategory,
    ChecklistItem,
    Expression,
    Finding,
    Overall,
    RequirementStatus,
    Result,
    RoadmapStep,
    Rule,
    RuleSet,
    numeric_threshold,
)

VERSION = "phase9-v1"
State = Literal["yes", "no", "unknown", "review", "na"]
NUMERIC = {"gt": gt, "gte": ge, "lt": lt, "lte": le}


@dataclass(frozen=True)
class Decision:
    state: State
    detail: str
    value: str | None = None


def presence(status: Status, expiry: date | None, on: date) -> Decision:
    if status == "available" and (expiry is None or expiry >= on):
        return Decision("yes", "Declared available.", "Available")
    if status in {"not_available", "expired"} or (expiry and expiry < on):
        return Decision("no", "Declared unavailable or expired.", "Unavailable or expired")
    return Decision(
        "unknown",
        "The relevant registration or evidence is not confirmed.",
        status.replace("_", " "),
    )


def apply_rule(expr: Expression, data: ProfileData, on: date) -> Decision:
    if expr.op == "manual":
        return Decision("review", "The source does not support a reliable automatic comparison.")
    if expr.op in {"all_of", "any_of", "conditional"}:
        first = apply_rule(expr.children[0], data, on)
        if expr.op == "conditional":
            if first.state == "no":
                return Decision(
                    "na", "The reviewed condition does not apply to the declared profile."
                )
            if first.state != "yes":
                return Decision(
                    first.state, "Applicability of this requirement needs confirmation."
                )
            return apply_rule(expr.children[1], data, on)
        items = [first, *(apply_rule(child, data, on) for child in expr.children[1:])]
        states = {item.state for item in items if item.state != "na"}
        if not states:
            return Decision("na", "None of the reviewed branches applies.")
        if expr.op == "all_of" and "no" in states:
            return Decision("no", "At least one required branch is not satisfied.")
        if expr.op == "any_of" and "yes" in states:
            return Decision("yes", "At least one reviewed alternative is satisfied.")
        if "review" in states:
            return Decision("review", "At least one branch requires manual verification.")
        if "unknown" in states:
            return Decision("unknown", "At least one necessary branch needs more information.")
        return Decision(
            "yes" if expr.op == "all_of" else "no",
            "All required branches pass."
            if expr.op == "all_of"
            else "No supported alternative passes.",
        )

    field = expr.field
    assert field is not None
    when = expr.as_of or on
    registrations: dict[str, Registration] = {
        item.kind: item for item in data.registrations if item.kind != "other"
    }
    if field in {"pan", "gst", "udyam", "gem_seller", "dpiit", "udyam_proof", "dpiit_proof"}:
        record = registrations.get(field.removesuffix("_proof"))
        if record is None:
            return Decision("unknown", "Add the applicable registration to the profile.")
        observed = record.supporting_document if field.endswith("_proof") else record.status
        fact = presence(observed, record.expires_on, when)
        if expr.op == "exists" or fact.state == "unknown":
            return fact
        actual: str | Decimal | int | date | list[str] | None = (
            "available" if fact.state == "yes" else "not_available"
        )
    elif field == "certification":
        matching = [
            entry
            for entry in data.certifications
            if expr.certification_kind
            and entry.kind.casefold() == expr.certification_kind.casefold()
            and (not expr.scope or (entry.scope or "").casefold() == expr.scope.casefold())
        ]
        if not matching:
            return Decision(
                "unknown", "Add certification evidence for the specified type and scope."
            )
        flags = [
            (
                Decision("unknown", "A validity date or issuer is missing.")
                if expr.op == "valid_on_date"
                and entry.status == "available"
                and (entry.expires_on is None or entry.issued_on is None or not entry.issuer)
                else Decision("no", "The certificate is not yet valid on the required date.")
                if entry.issued_on and entry.issued_on > when
                else presence(entry.status, entry.expires_on, when)
            )
            for entry in matching
        ]
        certificate_states: set[State] = {flag.state for flag in flags}
        if "yes" in certificate_states and "no" in certificate_states:
            return Decision("review", "Matching certification declarations conflict.")
        return next(
            (flag for flag in flags if flag.state == "yes"),
            next((flag for flag in flags if flag.state == "unknown"), flags[0]),
        )
    elif field in {"turnover_average", "turnover_minimum"}:
        if not expr.years:
            return Decision("review", "The financial years or averaging basis are not established.")
        by_year = {item.start_year: item.turnover_inr for item in data.financials.turnover}
        missing = [year for year in expr.years if year not in by_year]
        if missing:
            years = ", ".join(f"{year}–{year + 1}" for year in missing)
            return Decision("unknown", f"Add turnover for financial years {years}.")
        values = [by_year[year] for year in expr.years]
        actual = (
            min(values) if field == "turnover_minimum" else sum(values, Decimal(0)) / len(values)
        )
    elif field == "completed_projects":
        if not expr.scope or not data.experience.completed_projects:
            return Decision(
                "unknown", "Add completed contracts and confirm their applicable scope."
            )
        matches = [
            entry
            for entry in data.experience.completed_projects
            if entry.scope.casefold() == expr.scope.casefold()
            and (not expr.period_start or entry.completed_on >= expr.period_start)
            and entry.completed_on <= when
        ]
        if not matches:
            return Decision("review", "Confirm project similarity or add missing project details.")
        actual = len(matches)
    elif field in {"oem", "authorized_reseller", "audited_statements", "turnover_certificates"}:
        status_value: Status = {
            "oem": data.capabilities.oem,
            "authorized_reseller": data.capabilities.authorized_reseller,
            "audited_statements": data.financials.audited_statements,
            "turnover_certificates": data.financials.turnover_certificates,
        }[field]
        fact = presence(status_value, None, when)
        if expr.op == "exists" or fact.state == "unknown":
            return fact
        actual = "available" if fact.state == "yes" else "not_available"
    else:
        actual = {
            "business_type": data.business.business_type,
            "emd_budget": data.financials.emd_budget_inr,
            "working_capital": data.financials.working_capital_inr,
            "net_worth": data.financials.net_worth_inr,
            "established_on": data.business.established_on,
            "delivery_locations": data.capabilities.delivery_locations,
            "relevant_years": data.experience.relevant_years,
            "operation_years": data.experience.operation_years,
            "products": data.capabilities.products,
            "services": data.capabilities.services,
            "government_contracts": data.experience.government_contracts,
            "private_contracts": data.experience.private_contracts,
        }.get(field)
    if actual is None or actual == []:
        return Decision("unknown", "Add the requested declaration to the profile.")
    if (
        expr.op in NUMERIC
        or expr.op == "between"
        or (
            expr.op in {"equals", "not_equals"}
            and (field in NUMBER_FIELDS or isinstance(actual, date))
        )
    ):
        if isinstance(actual, list) or expr.value is None:
            return Decision("review", "This comparison needs a reviewed threshold.")
        operands = expr.value if isinstance(expr.value, list) else [expr.value]
        if isinstance(actual, date):
            observed_number = Decimal(actual.toordinal())
            bounds = [Decimal(date.fromisoformat(str(item)).toordinal()) for item in operands]
        else:
            observed_number = Decimal(actual)
            bounds = [numeric_threshold(item, expr.unit) for item in operands]
        if expr.op == "between":
            passed = bounds[0] <= observed_number <= bounds[1]
        elif expr.op in {"equals", "not_equals"}:
            passed = (observed_number == bounds[0]) == (expr.op == "equals")
        else:
            passed = NUMERIC[expr.op](observed_number, bounds[0])
        if field == "completed_projects" and not passed:
            return Decision(
                "review", "Confirm completeness and similarity of declared projects.", str(actual)
            )
    elif expr.op == "in" and isinstance(expr.value, list):
        passed = str(actual).casefold() in {value.casefold() for value in expr.value}
    elif expr.op == "contains" and isinstance(actual, list):
        passed = str(expr.value).casefold() in {entry.casefold() for entry in actual}
        if not passed:
            return Decision("review", "Product or service equivalence requires a manual check.")
    elif expr.op == "exists":
        passed = True
    elif expr.op in {"equals", "not_equals"}:
        passed = (str(actual).casefold() == str(expr.value).casefold()) == (expr.op == "equals")
    else:
        return Decision("review", "This comparison needs manual review.")
    value = ", ".join(actual) if isinstance(actual, list) else str(actual)
    return Decision(
        "yes" if passed else "no",
        "The declared value satisfies the reviewed comparison."
        if passed
        else "The declared value does not satisfy the reviewed comparison.",
        value,
    )


def describe(expr: Expression) -> str | None:
    if expr.children:
        parts = [describe(part) for part in expr.children]
        separator = {"all_of": " AND ", "any_of": " OR ", "conditional": " THEN "}.get(expr.op, " ")
        return "(" + separator.join(part or "review" for part in parts) + ")"
    if expr.field is None:
        return None
    field = expr.field.replace("_", " ")
    if expr.years:
        field += " (" + ", ".join(f"{year}–{year + 1}" for year in expr.years) + ")"
    if expr.certification_kind:
        field += " " + expr.certification_kind + (f" for {expr.scope}" if expr.scope else "")
    if isinstance(expr.value, list):
        return field + ": " + ", ".join(expr.value) + (f" {expr.unit}" if expr.unit else "")
    return (
        field
        + (f": {expr.value}" if expr.value is not None else "")
        + (f" {expr.unit}" if expr.unit else "")
    )


def assess_rule(rule: Rule, profile: ProfileData, on: date) -> Finding:
    state: RequirementStatus
    evidence = list(rule.evidence)
    exemption = None
    decision = Decision("review", "Check this clause with the issuer.")
    if rule.source_status != "confirmed":
        state = "source_conflict" if rule.source_status == "conflict" else "source_incomplete"
    else:
        decision = apply_rule(rule.expression, profile, on)
        states: dict[State, RequirementStatus] = {
            "yes": "satisfied",
            "no": "not_satisfied",
            "unknown": "information_required",
            "review": "manual_review_required",
            "na": "not_applicable",
        }
        state = states[decision.state]
        if rule.classification == "conditional" and state == "information_required":
            state = "conditional"
        if rule.exemption and state in {"not_satisfied", "information_required", "conditional"}:
            exception = apply_rule(rule.exemption, profile, on)
            evidence.extend(rule.exemption_evidence)
            exemption = rule.exemption_label
            if exception.state == "yes":
                state = "exempted"
                decision = Decision(
                    "yes",
                    "The cited exemption applies on the available self-declared evidence.",
                    decision.value,
                )
            elif exception.state in {"unknown", "review"}:
                state = "conditional"
                decision = Decision(
                    "unknown",
                    "Verify all conditions and proof before relying on this exemption.",
                    decision.value,
                )
    actions: dict[RequirementStatus, str] = {
        "satisfied": "Check and prepare the evidence named in the tender.",
        "not_satisfied": "Review the stated threshold before deciding whether to apply.",
        "information_required": "Update the relevant declaration in your business profile.",
        "conditional": "Verify the cited condition and provide supporting evidence.",
        "exempted": "Keep the cited exemption and any required proof ready.",
        "not_applicable": "Recheck applicability if your declaration changes.",
        "manual_review_required": (
            "Compare the source clause and your supporting documents manually."
        ),
        "source_incomplete": "Consult the latest complete tender documents.",
        "source_conflict": "Verify the conflicting clauses and the current corrigenda.",
    }
    action_category: ActionCategory
    if state == "information_required":
        action_category = "missing_profile_information"
    elif state in {"conditional", "manual_review_required", "source_incomplete", "source_conflict"}:
        action_category = "verification_required"
    elif rule.classification == "mandatory" and state != "not_applicable":
        action_category = "mandatory_requirement"
    else:
        action_category = "optional_preparation"
    return Finding(
        id=rule.id,
        title=rule.title,
        category=rule.category,
        classification=rule.classification,
        status=state,
        operator=rule.expression.op,
        required=describe(rule.expression),
        declared=decision.value,
        explanation=decision.detail,
        next_action=actions[state],
        action_category=action_category,
        missing_information=decision.detail if state == "information_required" else None,
        exemption=exemption,
        evidence=evidence,
        resolvable=True
        if state in {"information_required", "conditional"}
        or (
            state == "not_satisfied"
            and rule.category in {"registrations", "certification", "documents"}
        )
        else None,
    )


def readiness_only(expr: Expression) -> bool:
    return expr.field == "emd_budget" or (
        bool(expr.children) and all(readiness_only(child) for child in expr.children)
    )


def assess(
    review: RuleSet,
    profile: ProfileData,
    on: date,
    deadline: date | None,
    *,
    require_readiness: bool = False,
) -> Result:
    findings = [assess_rule(rule, profile, on) for rule in review.rules]
    gates = [
        row
        for rule, row in zip(review.rules, findings, strict=True)
        if row.classification != "optional"
        and row.status != "not_applicable"
        and (require_readiness or not readiness_only(rule.expression))
    ]
    statuses = {row.status for row in gates}
    overall: Overall
    if "not_satisfied" in statuses:
        overall = "requirements_not_met"
    elif (
        not review.complete
        or not gates
        or {"source_incomplete", "source_conflict", "manual_review_required"} & statuses
    ):
        overall = "manual_review_required"
    elif {"conditional", "information_required"} & statuses:
        overall = "more_information_required"
    else:
        overall = "potentially_eligible"
    counts = {
        key: sum(row.status == key for row in findings)
        for key in (
            "satisfied",
            "not_satisfied",
            "information_required",
            "exempted",
            "manual_review_required",
            "conditional",
            "source_incomplete",
            "source_conflict",
        )
    }
    checklist: list[ChecklistItem] = []
    for rule, finding in zip(review.rules, findings, strict=True):
        for title in dict.fromkeys(rule.documents):
            ident = sha256(f"{rule.id}:{title.casefold()}".encode()).hexdigest()[:32]
            checklist.append(
                ChecklistItem(
                    id=ident,
                    title=title,
                    requirement_id=rule.id,
                    classification=rule.classification,
                    applicability=finding.status,
                    exemption=finding.exemption,
                    evidence=finding.evidence,
                    status="not_applicable"
                    if finding.status == "not_applicable"
                    else "not_started",
                )
            )
    roadmap = [
        RoadmapStep(
            title="Read the current tender notice",
            description="Confirm the procurement scope, submission deadline and amendments.",
            priority="general",
            deadline=deadline,
        )
    ]
    priority_status = {
        "not_satisfied": 0,
        "information_required": 1,
        "conditional": 2,
        "manual_review_required": 2,
        "source_incomplete": 2,
        "source_conflict": 2,
    }
    ordered = sorted(
        findings,
        key=lambda row: (
            row.classification == "optional",
            priority_status.get(row.status, 3),
        ),
    )
    for row in ordered:
        roadmap.append(
            RoadmapStep(
                title=row.title,
                description=row.next_action,
                requirement_id=row.id,
                evidence=row.evidence,
                priority="required" if row.classification == "mandatory" else "review",
                deadline=deadline,
                completion="not_applicable" if row.status == "not_applicable" else "not_started",
            )
        )
    roadmap.append(
        RoadmapStep(
            title="Verify your application before submission",
            description="Compare declarations and supporting documents with the official tender.",
            priority="general",
            deadline=deadline,
        )
    )
    return Result(
        overall=overall,
        explanation="Guidance based on reviewed tender clauses and self-declared data.",
        findings=findings,
        checklist=checklist,
        roadmap=roadmap,
        counts=counts,
    )
