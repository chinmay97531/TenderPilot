import json
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.profile import ProfileData
from app.alerts.ranking import Ranked, rank_tenders
from app.alerts.spec import CANDIDATE_LIMIT, PAGE_LIMIT
from app.core.config import Settings
from app.db.models.account import BusinessProfile, EligibilityAssessment
from app.db.models.alerts import SavedSearch
from app.db.models.tender import Tender, TenderCategory
from app.eligibility.repository import fingerprint
from app.eligibility.rules import Result
from app.repositories.tenders import tender_rows
from app.schemas.tenders import TenderFilters, TenderSummary

RecommendationKind = Literal[
    "relevant", "potentially_eligible", "additional_information", "resolvable_gaps"
]


class Recommendation(Ranked):
    kind: RecommendationKind = "relevant"


def _tokens(data: ProfileData) -> set[str]:
    values = [
        *data.preferences.categories,
        *data.preferences.industries,
        *data.preferences.locations,
        *data.capabilities.product_categories,
        *data.capabilities.service_categories,
        *data.capabilities.products,
        *data.capabilities.services,
        *data.capabilities.manufacturing,
        *data.capabilities.distribution,
        *data.business.activities,
        *data.business.locations,
        *data.capabilities.delivery_locations,
        *data.capabilities.service_locations,
    ]
    if data.business.industry:
        values.append(data.business.industry)
    return {item.casefold() for item in values}


def _apply_assessment(item: Ranked, result: Result | None, current: bool) -> Recommendation | None:
    kind: RecommendationKind = "relevant"
    reasons = list(item.reasons)
    if result is None:
        reasons.append("Eligibility has not been assessed.")
    elif not current:
        reasons.append("The saved eligibility assessment is out of date.")
    elif result.overall == "potentially_eligible":
        kind = "potentially_eligible"
        reasons.append("Previously evaluated requirements satisfied.")
    elif result.overall == "more_information_required":
        kind = "additional_information"
        reasons.append("A current assessment still needs more information.")
    elif result.overall == "requirements_not_met":
        resolvable = any(finding.resolvable for finding in result.findings)
        if resolvable:
            kind = "resolvable_gaps"
            reasons.append("A current assessment has gaps that can be reviewed.")
        elif not item.reasons:
            return None
    return Recommendation(
        tender=item.tender,
        relevance=item.relevance,
        signals=item.signals,
        reasons=reasons,
        kind=kind,
    )


async def _candidates(
    session: AsyncSession, profile: BusinessProfile, data: ProfileData, searches: list[SavedSearch]
) -> list[TenderSummary]:
    now = datetime.now(UTC)
    tokens = _tokens(data)
    identifiers: list[UUID] = []
    if tokens:
        clauses: list[ColumnElement[bool]] = []
        for token in tokens:
            clauses.extend(
                (
                    func.lower(Tender.title).contains(token, autoescape=True),
                    func.lower(TenderCategory.name) == token,
                    func.lower(Tender.state) == token,
                    func.lower(Tender.city) == token,
                )
            )
        query = tender_rows().where(
            Tender.source_status.not_in(("closed", "cancelled")),
            or_(
                Tender.closes_at.is_(None),
                Tender.closes_at > now + timedelta(days=data.preferences.minimum_days_to_close),
            ),
            or_(*clauses),
        )
        if data.financials.contract_limit_inr is not None:
            query = query.where(
                or_(
                    Tender.estimated_value.is_(None),
                    Tender.estimated_value <= data.financials.contract_limit_inr,
                )
            )
        rows = (
            await session.execute(
                query.order_by(Tender.closes_at.asc().nulls_last(), Tender.id).limit(
                    CANDIDATE_LIMIT
                )
            )
        ).mappings()
        identifiers.extend(row["id"] for row in rows)
    from app.repositories.tenders import search_tenders

    for search in searches:
        filters = TenderFilters.model_validate(search.filters)
        filters.page = 1
        filters.page_size = 20
        page = await search_tenders(session, filters)
        identifiers.extend(item.id for item in page.items)
    chosen = list(dict.fromkeys(identifiers))[:CANDIDATE_LIMIT]
    if not chosen:
        return []
    loaded = (await session.execute(tender_rows().where(Tender.id.in_(chosen)))).mappings()
    by_id = {row["id"]: TenderSummary.model_validate(row) for row in loaded}
    return [by_id[item] for item in chosen if item in by_id]


async def recommendations(
    session: AsyncSession,
    profile: BusinessProfile | None,
    *,
    offset: int = 0,
    limit: int = 10,
) -> list[Recommendation]:
    if profile is None:
        return []
    limit = min(max(limit, 1), PAGE_LIMIT)
    offset = max(offset, 0)
    data = ProfileData.model_validate(profile.data)
    searches = list(
        await session.scalars(
            select(SavedSearch)
            .where(SavedSearch.user_id == profile.user_id, SavedSearch.enabled.is_(True))
            .order_by(SavedSearch.id)
        )
    )
    found = await _candidates(session, profile, data, searches)
    ranked = rank_tenders(
        data,
        found,
        [TenderFilters.model_validate(item.filters) for item in searches],
        now=datetime.now(UTC),
    )
    if not ranked:
        return []
    history = (
        await session.execute(
            select(EligibilityAssessment)
            .where(
                EligibilityAssessment.profile_id == profile.id,
                EligibilityAssessment.tender_id.in_([item.tender.id for item in ranked]),
            )
            .distinct(EligibilityAssessment.tender_id)
            .order_by(
                EligibilityAssessment.tender_id,
                EligibilityAssessment.created_at.desc(),
            )
        )
    ).scalars()
    prior = {row.tender_id: row for row in history}
    tenders = {
        row.id: row
        for row in await session.scalars(
            select(Tender).where(Tender.id.in_(list(prior)), Tender.catalog_visible.is_(True))
        )
    }
    from app.eligibility.repository import current_releases

    releases = await current_releases(session, list(tenders.values()))
    output: list[Recommendation] = []
    for item in ranked:
        row = prior.get(item.tender.id)
        result = Result.model_validate(row.result) if row else None
        current = False
        if row and (tender := tenders.get(item.tender.id)) and (release := releases.get(tender.id)):
            current = row.fingerprint == fingerprint(profile, release, tender)
        viewed = _apply_assessment(item, result, current)
        if viewed:
            output.append(viewed)
    return output[offset : offset + limit]


def cache_key(user_id: UUID, version: int, digest: str, offset: int, limit: int) -> str:
    return f"recommendations:{user_id}:{version}:{digest}:{offset}:{limit}"


async def cached_recommendations(
    session: AsyncSession,
    profile: BusinessProfile | None,
    cache: Redis | None,
    settings: Settings,
    *,
    offset: int = 0,
    limit: int = 10,
) -> list[Recommendation]:
    version = profile.version if profile else 0
    user_id = profile.user_id if profile else None
    digest = "none"
    if profile:
        stamp = await session.scalar(
            select(func.max(EligibilityAssessment.created_at)).where(
                EligibilityAssessment.profile_id == profile.id
            )
        )
        searches = (
            await session.execute(
                select(SavedSearch.id, SavedSearch.updated_at, SavedSearch.enabled)
                .where(SavedSearch.user_id == profile.user_id)
                .order_by(SavedSearch.id)
            )
        ).all()
        digest = json.dumps(
            {
                "assessment": stamp.isoformat() if stamp else None,
                "searches": [
                    (str(item.id), item.updated_at.isoformat(), item.enabled) for item in searches
                ],
            },
            separators=(",", ":"),
        )
    key = cache_key(user_id or UUID(int=0), version, digest, offset, limit)
    if cache is not None and user_id is not None:
        try:
            stored = await cache.get(key)
        except RedisError:
            stored = None
        if stored:
            return [Recommendation.model_validate(item) for item in json.loads(stored)]
    rows = await recommendations(session, profile, offset=offset, limit=limit)
    if cache is not None and user_id is not None:
        try:
            await cache.set(
                key,
                json.dumps([row.model_dump(mode="json") for row in rows]),
                ex=settings.cache_default_ttl,
            )
        except RedisError:
            pass
    return rows
