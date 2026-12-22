"""Explainable recommendation scores.

Relevance is the share of known signals that match. It is not a probability of
winning a tender. A signal that the profile or the tender does not provide is
left out of both the total and the denominator. Remaining time changes the
order of tenders that already match an interest. Time alone does not recommend
a tender.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.accounts.profile import ProfileData
from app.schemas.tenders import TenderFilters, TenderSummary

SignalName = Literal["category", "capability", "location", "preference", "time"]
WEIGHTS: dict[SignalName, Decimal] = {
    "category": Decimal("0.40"),
    "capability": Decimal("0.20"),
    "location": Decimal("0.15"),
    "preference": Decimal("0.15"),
    "time": Decimal("0.10"),
}
FOUR = Decimal("0.0001")


class Signal(BaseModel):
    name: SignalName
    weight: Decimal
    score: Decimal


class Ranked(BaseModel):
    tender: TenderSummary
    relevance: Decimal
    signals: list[Signal]
    reasons: list[str]


def quantize(value: Decimal) -> Decimal:
    return value.quantize(FOUR)


def open_for_recommendation(status: str, closes_at: datetime | None, now: datetime) -> bool:
    if status in {"expired", "cancelled"}:
        return False
    return closes_at is None or closes_at > now


def over_contract_limit(limit: Decimal | None, value: Decimal | None) -> bool:
    return limit is not None and value is not None and value > limit


def _fold(values: list[str]) -> set[str]:
    return {item.casefold() for item in values if item.strip()}


def _hit(needles: set[str], *haystacks: str | None) -> bool | None:
    if not needles:
        return None
    text = " ".join(item.casefold() for item in haystacks if item)
    if not text.strip():
        return None
    return any(needle == text or needle in text.split() or needle in text for needle in needles)


def _place(locations: set[str], city: str | None, state: str | None) -> bool | None:
    if not locations:
        return None
    values = [item.casefold() for item in (city, state) if item]
    if not values:
        return None
    return any(
        place == value or place in value or value in place
        for place in locations
        for value in values
    )


def _search_match(filters: TenderFilters, tender: TenderSummary) -> bool:
    if filters.q:
        query = filters.q.casefold()
        if query not in tender.title.casefold() and query not in tender.reference_number.casefold():
            return False
    pairs = (
        (filters.state, tender.state),
        (filters.city, tender.city),
        (filters.category, tender.category),
        (filters.source, tender.source_key),
        (filters.tender_type, tender.tender_type),
        (filters.status, tender.status),
        (filters.department, tender.department),
        (filters.organization, tender.organization),
        (filters.ministry, tender.ministry),
        (filters.reference, tender.reference_number),
    )
    for expected, actual in pairs:
        if expected and (actual is None or expected.casefold() not in actual.casefold()):
            return False
    if filters.msme_exemption is not None and tender.msme_exemption is not filters.msme_exemption:
        return False
    if filters.min_value is not None and (
        tender.estimated_value is None or tender.estimated_value < filters.min_value
    ):
        return False
    if filters.max_value is not None and (
        tender.estimated_value is None or tender.estimated_value > filters.max_value
    ):
        return False
    if filters.min_emd is not None and (tender.emd is None or tender.emd < filters.min_emd):
        return False
    if filters.max_emd is not None and (tender.emd is None or tender.emd > filters.max_emd):
        return False
    closing = tender.closes_at.date() if tender.closes_at else None
    if filters.closing_from and (closing is None or closing < filters.closing_from):
        return False
    if filters.closing_to and (closing is None or closing > filters.closing_to):
        return False
    return any(
        (
            filters.q,
            filters.state,
            filters.city,
            filters.category,
            filters.source,
            filters.tender_type,
            filters.status,
            filters.department,
            filters.organization,
            filters.ministry,
            filters.reference,
            filters.msme_exemption is not None,
            filters.min_value,
            filters.max_value,
            filters.min_emd,
            filters.max_emd,
            filters.closing_from,
            filters.closing_to,
        )
    )


def _time_score(closes_at: datetime, now: datetime) -> Decimal:
    remaining = closes_at - now
    if remaining <= timedelta(days=7):
        return Decimal(1)
    if remaining <= timedelta(days=30):
        return Decimal("0.6")
    return Decimal("0.3")


def rank_tenders(
    data: ProfileData,
    tenders: list[TenderSummary],
    searches: list[TenderFilters],
    *,
    now: datetime,
) -> list[Ranked]:
    categories = _fold(
        [
            *data.preferences.categories,
            *data.capabilities.product_categories,
            *data.capabilities.service_categories,
            *([data.business.industry] if data.business.industry else []),
        ]
    )
    capabilities = _fold(
        [
            *data.capabilities.products,
            *data.capabilities.services,
            *data.capabilities.manufacturing,
            *data.capabilities.distribution,
            *data.business.activities,
        ]
    )
    locations = _fold(
        [
            *data.preferences.locations,
            *data.business.locations,
            *data.capabilities.delivery_locations,
            *data.capabilities.service_locations,
        ]
    )
    industries = _fold(data.preferences.industries)
    minimum = data.preferences.min_tender_value_inr
    maximum = data.preferences.max_tender_value_inr
    ranked: list[Ranked] = []
    for tender in tenders:
        if not open_for_recommendation(tender.status, tender.closes_at, now):
            continue
        if over_contract_limit(data.financials.contract_limit_inr, tender.estimated_value):
            continue
        if tender.closes_at is not None and tender.closes_at <= now + timedelta(
            days=data.preferences.minimum_days_to_close
        ):
            continue
        scores: dict[SignalName, Decimal] = {}
        reasons: list[str] = []
        category_hit = _hit(categories, tender.category, tender.title)
        if category_hit is not None:
            scores["category"] = Decimal(1 if category_hit else 0)
            if category_hit:
                reasons.append("Matches your business category.")
        capability_hit = _hit(capabilities, tender.title)
        if capability_hit is not None:
            scores["capability"] = Decimal(1 if capability_hit else 0)
            if capability_hit:
                reasons.append("Relevant to your declared capabilities.")
        place = _place(locations, tender.city, tender.state)
        if place is not None:
            scores["location"] = Decimal(1 if place else 0)
            if place:
                reasons.append("Located in your preferred region.")
        search_hit = any(_search_match(item, tender) for item in searches)
        industry_hit = _hit(industries, tender.category, tender.title) if industries else False
        value_hit = (
            tender.estimated_value is not None
            and (minimum is not None or maximum is not None)
            and (
                (minimum is None or tender.estimated_value >= minimum)
                and (maximum is None or tender.estimated_value <= maximum)
            )
        )
        if searches or industries or value_hit:
            scores["preference"] = Decimal(1 if search_hit or industry_hit or value_hit else 0)
            if search_hit:
                reasons.append("Matches your saved search.")
            elif industry_hit:
                reasons.append("Matches a preferred industry.")
            if value_hit:
                reasons.append("Fits your preferred tender value range.")
        if tender.closes_at is not None and any(score > 0 for score in scores.values()):
            scores["time"] = _time_score(tender.closes_at, now)
            if tender.closes_at - now <= timedelta(days=7):
                reasons.append("Closing soon.")
        if not any(score > 0 for name, score in scores.items() if name != "time"):
            continue
        weight = sum((WEIGHTS[name] for name in scores), Decimal(0))
        total = sum((WEIGHTS[name] * score for name, score in scores.items()), Decimal(0))
        relevance = quantize(total / weight)
        if tender.msme_exemption:
            reasons.append(
                "The notice records an MSME exemption. Confirm that it applies to your business."
            )
        ranked.append(
            Ranked(
                tender=tender,
                relevance=relevance,
                signals=[
                    Signal(name=name, weight=WEIGHTS[name], score=score)
                    for name, score in scores.items()
                ],
                reasons=reasons,
            )
        )
    ranked.sort(
        key=lambda item: (
            -item.relevance,
            item.tender.closes_at or datetime.max.replace(tzinfo=UTC),
            str(item.tender.id),
        )
    )
    return ranked
