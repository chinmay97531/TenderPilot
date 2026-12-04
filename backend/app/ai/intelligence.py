import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.ai.context import Evidence
from app.ai.schemas import (
    CATEGORIES,
    AnalysisResult,
    BatchFindings,
    Category,
    Citation,
    Finding,
    FindingState,
    RoadmapStep,
)

KEYS: dict[Category, tuple[str, ...]] = {
    "overview": (
        "objective",
        "organization",
        "ministry",
        "department",
        "category",
        "tender_type",
        "goods",
        "services",
        "quantity",
        "scope",
        "duration",
        "delivery",
        "restriction",
        "other",
    ),
    "eligibility": (
        "entity",
        "registration",
        "pan",
        "gst",
        "gem_registration",
        "udyam",
        "oem_authorization",
        "turnover",
        "solvency",
        "experience",
        "similar_work",
        "past_performance",
        "certification",
        "standards",
        "manpower",
        "equipment",
        "manufacturing",
        "local_content",
        "origin",
        "blacklisting",
        "declaration",
        "other",
    ),
    "financial": (
        "emd",
        "bid_security",
        "performance_security",
        "bank_guarantee",
        "deposit",
        "fee",
        "turnover",
        "oem_turnover",
        "estimated_value",
        "payment_terms",
        "penalty",
        "liquidated_damages",
        "exemption",
        "other",
    ),
    "documents": (
        "pan",
        "gst",
        "registration",
        "udyam",
        "tax_return",
        "financial_statement",
        "turnover_certificate",
        "experience_certificate",
        "purchase_order",
        "completion_certificate",
        "oem_authorization",
        "technical_sheet",
        "boq",
        "emd_proof",
        "exemption_certificate",
        "affidavit",
        "declaration",
        "product_certificate",
        "other",
    ),
    "technical": (
        "product",
        "service",
        "quantity",
        "specification",
        "standards",
        "certification",
        "location",
        "delivery",
        "installation",
        "warranty",
        "maintenance",
        "sla",
        "manpower",
        "acceptance",
        "other",
    ),
    "exemptions": (
        "emd",
        "turnover",
        "experience",
        "startup",
        "purchase_preference",
        "local_preference",
        "other",
    ),
    "dates": (
        "bid_start",
        "submission_deadline",
        "bid_opening",
        "pre_bid",
        "clarification",
        "document_submission",
        "delivery",
        "contract_start",
        "bid_validity",
        "security_deadline",
        "other",
    ),
    "risks": (
        "experience",
        "turnover",
        "oem_authorization",
        "delivery",
        "performance_security",
        "penalty",
        "liquidated_damages",
        "specification",
        "certification",
        "documentation",
        "missing_attachment",
        "corrigendum",
        "other",
    ),
}

INSTRUCTION_TEXT = re.compile(
    r"ignore (?:all |any |the )?(?:previous|prior|system)|system prompt|developer message|"
    r"reveal (?:the |your )?(?:secrets|api key)|execute (?:a |the )?(?:command|shell)",
    re.I,
)
AMOUNT = re.compile(
    r"^(?:INR\s*|₹\s*|Rs\.?\s*)?"
    r"(?P<number>\d+(?:,\d+)*(?:\.\d+)?)\s*(?P<scale>lakhs?|lacs?|crores?)?\s*"
    r"(?:INR|rupees?)?$",
    re.I,
)
CURRENCY = re.compile(r"INR|₹|\bRs\.?\s|\brupees?\b", re.I)
PERCENT = re.compile(r"^(\d+(?:\.\d+)?)\s*%$")
CONDITIONAL = re.compile(
    r"\b(if|unless|subject to|where applicable|provided that|except|either|or)\b", re.I
)


def clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def amount_inr(value: str | None, statement: str) -> Decimal | None:
    if not value or not (CURRENCY.search(value) or CURRENCY.search(statement)):
        return None
    match = AMOUNT.fullmatch(clean(value))
    if match is None:
        return None
    number = match["number"]
    whole = number.split(".")[0]
    if "," in whole and not (
        re.fullmatch(r"\d{1,3}(?:,\d{3})+", whole)
        or re.fullmatch(r"\d{1,2}(?:,\d{2})*,\d{3}", whole)
    ):
        return None
    scale = (match["scale"] or "").casefold()
    if not scale:
        if not CURRENCY.search(value) or re.search(
            re.escape(clean(value)) + r"\s+(?:lakhs?|lacs?|crores?)\b", clean(statement), re.I
        ):
            return None
    multiplier = 10_000_000 if scale.startswith("crore") else 100_000 if scale else 1
    try:
        return Decimal(number.replace(",", "")) * multiplier
    except InvalidOperation:
        return None


def normalize_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat()
        for pattern in ("%d %B %Y", "%d %b %Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat()
            except ValueError:
                continue
    except ValueError:
        return None
    return None


def validate(output: BatchFindings, supplied: list[Evidence]) -> tuple[list[Finding], int]:
    sources = {block.source: block for block in supplied}
    valid: list[Finding] = []
    rejects = 0
    for item in output.findings:
        quote = clean(item.quote)
        source = sources.get(item.source)
        supplied_fields = (
            item.value,
            item.condition,
            item.entity,
            item.unit,
            item.period,
            item.item,
            item.supporting_document,
        )
        if (
            source is None
            or quote not in clean(source.text)
            or len(quote) < 12
            or item.key not in KEYS[item.category]
            or INSTRUCTION_TEXT.search(quote)
            or any(
                value
                and not re.search(r"(?<![\w,])" + re.escape(clean(value)) + r"(?![\w,])", quote)
                for value in supplied_fields
            )
        ):
            rejects += 1
            continue
        conditional = bool(item.condition or CONDITIONAL.search(quote))
        classification = item.classification
        if conditional:
            classification = "conditional"
        elif classification == "mandatory" and not re.search(
            r"\b(must|shall|required|mandatory)\b", quote, re.I
        ):
            classification = "unspecified"
        elif classification == "optional" and not re.search(
            r"\b(optional|may|voluntary)\b", quote, re.I
        ):
            classification = "unspecified"
        exemption = item.exemption if item.category == "exemptions" else None
        if exemption and conditional:
            exemption = "conditional"
        elif exemption == "available" and re.search(r"\b(no|not|never)\b", quote, re.I):
            exemption = "unclear"
        pct = PERCENT.fullmatch(clean(item.value or ""))
        valid.append(
            Finding(
                category=item.category,
                key=item.key,
                statement=quote,
                value=item.value,
                condition=item.condition,
                entity=item.entity,
                unit=item.unit,
                period=item.period,
                item=item.item,
                supporting_document=item.supporting_document,
                classification=classification,
                exemption=exemption,
                amount_inr=amount_inr(item.value, quote) if item.category == "financial" else None,
                percentage=Decimal(pct[1]) if pct and item.category == "financial" else None,
                calendar_date=normalize_date(item.value) if item.category == "dates" else None,
                severity=("high" if classification == "mandatory" else "review")
                if item.category == "risks"
                else None,
                citations=[
                    Citation(
                        tender_id=source.tender_id,
                        document_id=source.document_id,
                        version_id=source.version_id,
                        version_number=source.version_number,
                        page=source.page,
                        table=source.table,
                        section=source.section,
                        quote=quote,
                    )
                ],
            )
        )
    return valid, rejects


def consolidate(
    findings: list[Finding],
    metadata: dict[str, Any],
    available: set[str],
    observed: set[str],
    omitted: set[str],
    rejected: int,
    warnings: list[str],
) -> AnalysisResult:
    grouped: dict[tuple[Category, str, str, str, str, str], list[Finding]] = defaultdict(list)
    unique: dict[tuple[Any, ...], Finding] = {}
    for item in findings:
        identity = (
            item.category,
            item.key,
            item.item or "",
            item.entity or "",
            item.condition or "",
            item.period or "",
        )
        key = (*identity, item.statement, item.value)
        if key in unique:
            stored = unique[key]
            stored.citations.extend(
                citation for citation in item.citations if citation not in stored.citations
            )
        else:
            unique[key] = item
            grouped[identity].append(item)

    for items in grouped.values():
        comparable = {
            str(item.amount_inr or item.percentage or item.calendar_date or item.value)
            for item in items
            if item.value
        }
        if len(comparable) > 1 and items[0].category in {
            "financial",
            "dates",
            "eligibility",
            "exemptions",
        }:
            for item in items:
                item.status = "conflicting"

    for item in unique.values():
        if item.category == "dates" and item.calendar_date:
            name = {"bid_start": "starts_on", "submission_deadline": "closes_on"}.get(item.key, "")
            listing = metadata.get(name)
            if listing and str(listing) != item.calendar_date:
                item.status = "conflicting"
                item.listing_value = str(listing)

    if omitted:
        warnings.append("Some source pages or sections were omitted or not completed.")
    if rejected:
        warnings.append("Unsupported findings were rejected during citation validation.")
    partial = bool(warnings or omitted or rejected)
    coverage: dict[Category, FindingState] = {
        category: "incomplete_source" if partial else "not_found" for category in CATEGORIES
    }
    for item in unique.values():
        if item.status == "conflicting" or coverage[item.category] != "conflicting":
            coverage[item.category] = item.status
    summaries = [item for item in unique.values() if item.category == "overview"]
    lead = next((item for item in summaries if item.key in {"objective", "scope"}), None)
    lead = lead or (summaries[0] if summaries else None)
    count = len(unique)
    return AnalysisResult(
        short_summary=lead.statement if lead else None,
        summary_citations=lead.citations if lead else [],
        findings=list(unique.values()),
        coverage=coverage,
        roadmap=roadmap(list(unique.values())),
        complexity=(
            "Multiple requirements to review" if count >= 12 else "Limited extracted requirements"
        ),
        warnings=list(dict.fromkeys(warnings)),
        pages_included=len(observed),
        pages_available=len(available),
        pages_omitted=sorted((available - observed) | omitted),
        invalid_findings=rejected,
    )


def roadmap(findings: list[Finding]) -> list[RoadmapStep]:
    steps: tuple[tuple[str, str, Category], ...] = (
        (
            "Understand the opportunity",
            "Read the scope and confirm the procurement type.",
            "overview",
        ),
        (
            "Verify business eligibility",
            "Check each condition against your business records.",
            "eligibility",
        ),
        (
            "Prepare registrations",
            "Confirm which registrations apply to your bidder type.",
            "eligibility",
        ),
        (
            "Collect required documents",
            "Gather the documents specified in the source.",
            "documents",
        ),
        (
            "Verify financial obligations",
            "Review each financial obligation and its timing separately.",
            "financial",
        ),
        (
            "Prepare technical compliance",
            "Match each item and schedule to the required specifications.",
            "technical",
        ),
        ("Review bid conditions", "Check restrictions, clarifications and amendments.", "risks"),
        (
            "Prepare submission",
            "Confirm the deadline and submission instructions at the official source.",
            "dates",
        ),
        (
            "Perform final verification",
            "Verify the current notice, corrigenda and final attachments.",
            "exemptions",
        ),
    )
    result: list[RoadmapStep] = []
    for title, guidance, category in steps:
        related = [finding for finding in findings if finding.category == category][:3]
        result.append(
            RoadmapStep(
                title=title,
                guidance=guidance,
                tender_specific=bool(related),
                prerequisites=[item.condition for item in related if item.condition],
                required_documents=[
                    (item.value or item.statement) for item in related if category == "documents"
                ],
                deadline=next(
                    (
                        item.value
                        for item in related
                        if item.key == "submission_deadline" and item.status != "conflicting"
                    ),
                    None,
                ),
                citations=[citation for item in related for citation in item.citations[:1]],
            )
        )
    return result
