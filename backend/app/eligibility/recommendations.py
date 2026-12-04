from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, literal_column, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.profile import ProfileData
from app.db.models.account import BusinessProfile, EligibilityAssessment
from app.db.models.tender import Tender
from app.eligibility.repository import current_releases, fingerprint, opportunity
from app.repositories.tenders import tender_rows
from app.schemas.tenders import TenderSummary

RecommendationKind = Literal[
    "relevant", "potentially_eligible", "additional_information", "resolvable_gaps"
]


class Recommendation(BaseModel):
    tender: TenderSummary
    kind: RecommendationKind
    reasons: list[str]


async def recommendations(
    session: AsyncSession, profile: BusinessProfile | None
) -> list[Recommendation]:
    if profile is None:
        return []
    data = ProfileData.model_validate(profile.data)
    category = {
        entry.casefold()
        for entry in [
            *data.preferences.categories,
            *data.preferences.industries,
            *data.capabilities.product_categories,
            *data.capabilities.service_categories,
            *([data.business.industry] if data.business.industry else []),
        ]
    }
    locations = {
        entry.casefold()
        for entry in [
            *data.preferences.locations,
            *data.business.locations,
            *data.capabilities.delivery_locations,
        ]
    }
    rows = (
        (
            await session.execute(
                tender_rows()
                .where(
                    Tender.closes_at
                    > datetime.now(UTC) + timedelta(days=data.preferences.minimum_days_to_close),
                    not_(Tender.source_status.in_(("closed", "cancelled"))),
                    Tender.tender_type.is_distinct_from("reverse_auction"),
                    or_(
                        Tender.source_key != "gem",
                        Tender.reference_number.regexp_match(r"^GEM/[0-9]{4}/B/[0-9]+$"),
                    ),
                )
                .order_by(Tender.closes_at, Tender.id)
                .limit(100)
            )
        )
        .mappings()
        .all()
    )
    if not rows:
        return []
    candidates = [TenderSummary.model_validate(row) for row in rows]
    ids = [item.id for item in candidates]
    history = (
        await session.execute(
            select(
                EligibilityAssessment.tender_id,
                EligibilityAssessment.fingerprint,
                EligibilityAssessment.result["overall"].astext,
                func.jsonb_path_exists(
                    EligibilityAssessment.result,
                    literal_column("'$.findings[*] ? (@.resolvable == true)'::jsonpath"),
                ),
            )
            .where(
                EligibilityAssessment.profile_id == profile.id,
                EligibilityAssessment.profile_version == profile.version,
                EligibilityAssessment.tender_id.in_(ids),
            )
            .distinct(EligibilityAssessment.tender_id)
            .order_by(
                EligibilityAssessment.tender_id,
                EligibilityAssessment.created_at.desc(),
            )
        )
    ).all()
    prior = {tender_id: (key, state, resolvable) for tender_id, key, state, resolvable in history}
    ranked: list[tuple[int, TenderSummary, list[str]]] = []
    for item in candidates:
        if data.financials.contract_limit_inr is not None and item.estimated_value is not None:
            if item.estimated_value > data.financials.contract_limit_inr:
                continue
        reasons = []
        if item.category and item.category.casefold() in category:
            reasons.append("Matches a declared category or industry.")
        if any(place and place.casefold() in locations for place in (item.city, item.state)):
            reasons.append("Matches a declared operating or preferred location.")
        if reasons or item.id in prior:
            ranked.append((len(reasons), item, reasons))
    ranked.sort(key=lambda entry: entry[0], reverse=True)
    selected = ranked[:10]
    tenders = {
        row.id: row
        for row in await session.scalars(
            select(Tender).where(
                Tender.id.in_([item.id for _, item, _ in selected]),
                Tender.catalog_visible.is_(True),
            )
        )
    }
    releases = await current_releases(
        session, [tender for tender in tenders.values() if tender.id in prior]
    )
    output: list[Recommendation] = []
    for _, item, reasons in selected:
        current = tenders.get(item.id)
        if current is None or not opportunity(current):
            continue
        kind: RecommendationKind = "relevant"
        if item.id in prior:
            key, state, resolvable = prior[item.id]
            release = releases.get(item.id)
            if release and key == fingerprint(profile, release, current):
                labels: dict[str, RecommendationKind] = {
                    "potentially_eligible": "potentially_eligible",
                    "more_information_required": "additional_information",
                    "requirements_not_met": "resolvable_gaps",
                }
                # An unmet threshold is not inherently resolvable. Only the
                # explicit incomplete/conditional outcome may flag a next step.
                if state == "requirements_not_met" and not resolvable:
                    if not reasons:
                        continue
                else:
                    kind = labels.get(state, "relevant")
                    reasons.append("A current assessment is available.")
        if reasons:
            output.append(Recommendation(tender=item, kind=kind, reasons=reasons))
    return output
