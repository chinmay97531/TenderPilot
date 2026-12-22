from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import ColumnElement, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.profile import ProfileData
from app.ai.repository import digest
from app.alerts.ranking import Ranked, open_for_recommendation, rank_tenders
from app.alerts.spec import CANDIDATE_LIMIT, PAGE_LIMIT
from app.core.config import Settings
from app.db.models.account import BusinessProfile, EligibilityAssessment, EligibilityRelease
from app.db.models.alerts import SavedSearch
from app.db.models.tender import Tender, TenderCategory
from app.eligibility.repository import current_releases, fingerprint, today
from app.eligibility.rules import Result, RuleSet
from app.repositories.tenders import search_window, tender_rows
from app.schemas.tenders import TenderFilters, TenderSummary

RecommendationKind = Literal[
    "relevant", "potentially_eligible", "additional_information", "resolvable_gaps"
]


ReviewSignal = Literal[
    "experience_exemption",
    "turnover_exemption",
    "emd_exemption",
    "zero_years",
    "missing",
    "review",
]


def reviewed_signals(review: RuleSet) -> list[ReviewSignal]:
    """Require explicit, cited single-field clauses. Never infer a waiver from silence."""
    signals: set[ReviewSignal] = set()
    for rule in review.rules:
        if rule.source_status != "confirmed" or rule.expression.op == "manual":
            continue
        expr = rule.expression
        if rule.exemption and rule.exemption_evidence:
            if expr.field in {
                "operation_years",
                "relevant_years",
                "completed_projects",
                "government_contracts",
                "private_contracts",
            }:
                signals.add("experience_exemption")
            elif expr.field in {"turnover_average", "turnover_minimum"}:
                signals.add("turnover_exemption")
            elif expr.field == "emd_budget":
                signals.add("emd_exemption")
    # Even a zero-year floor does not override a separate prior-work requirement.
    experience = [r for r in review.rules if r.category == "experience"]
    if (
        review.complete
        and experience
        and all(
            r.source_status == "confirmed"
            and r.expression.field == "relevant_years"
            and r.expression.op == "gte"
            and str(r.expression.value) == "0"
            for r in experience
        )
    ):
        signals.add("zero_years")
    return sorted(signals)


class Recommendation(Ranked):
    review_revision: int | None = None
    review_signals: list[ReviewSignal] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)

    kind: RecommendationKind = "relevant"


_RECOMMENDATION_PAGE = TypeAdapter(list[Recommendation])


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
        reasons.append("Potentially eligible. Verify all conditions and preparation gaps.")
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
        else:
            reasons.append(
                "A mandatory requirement was not met. Check the assessment before proceeding."
            )
    elif result.overall == "manual_review_required":
        reasons.append("Manual review is required before deciding whether to bid.")
    signals: list[ReviewSignal] = []
    if result and current:
        if result.overall in {
            "potentially_eligible",
            "manual_review_required",
            "more_information_required",
        }:
            signals.append("review")
        for status, title in [
            ("satisfied", "Satisfied"),
            ("not_satisfied", "Unmet"),
            ("information_required", "Missing information"),
            ("conditional", "Check conditions"),
            ("manual_review_required", "Verify manually"),
            ("source_incomplete", "Incomplete evidence"),
            ("source_conflict", "Conflicting evidence"),
            ("exempted", "Exemption requires proof"),
        ]:
            names = [row.title for row in result.findings if row.status == status]
            if names:
                reasons.append(
                    title + " · " + ", ".join(names[:3]) + (" …" if len(names) > 3 else "")
                )
                if status in {"not_satisfied", "information_required"}:
                    signals.append("missing")
    return Recommendation(
        tender=item.tender,
        relevance=item.relevance,
        signals=item.signals,
        reasons=reasons,
        kind=kind,
        review_signals=list(dict.fromkeys(signals)),
    )


async def _candidates(
    session: AsyncSession, data: ProfileData, searches: list[SavedSearch], *, now: datetime
) -> list[TenderSummary]:
    tokens = _tokens(data)
    candidates: dict[UUID, TenderSummary] = {}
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
        for row in rows:
            candidates[row["id"]] = TenderSummary.model_validate(row)
    # Saved matches are appended in search order and cannot displace a full prefix.
    for search in searches:
        if len(candidates) >= CANDIDATE_LIMIT:
            break
        filters = TenderFilters.model_validate(search.filters)
        filters.page = 1
        filters.page_size = 20
        items, _ = await search_window(session, filters)
        for item in items:
            candidates.setdefault(item.id, item)
    return list(candidates.values())[:CANDIDATE_LIMIT]


async def recommendations(
    session: AsyncSession,
    profile: BusinessProfile | None,
    *,
    offset: int = 0,
    limit: int = 10,
    now: datetime | None = None,
) -> list[Recommendation]:
    if profile is None:
        return []
    limit = min(max(limit, 1), PAGE_LIMIT)
    offset = max(offset, 0)
    moment = now or datetime.now(UTC)
    pages = await recommendation_pages(session, [profile], limit=limit, offset=offset, now=moment)
    return pages[profile.user_id]


async def recommendation_pages(
    session: AsyncSession,
    profiles: list[BusinessProfile],
    *,
    now: datetime,
    limit: int,
    offset: int = 0,
) -> dict[UUID, list[Recommendation]]:
    """For a bounded scan, share public reads only. Keep ranking and history owner-specific."""
    if not profiles:
        return {}
    searches: dict[UUID, list[SavedSearch]] = {p.user_id: [] for p in profiles}
    for search in await session.scalars(
        select(SavedSearch)
        .where(SavedSearch.user_id.in_(searches), SavedSearch.enabled.is_(True))
        .order_by(SavedSearch.id)
    ):
        searches[search.user_id].append(search)
    pool: dict[tuple[object, ...], list[TenderSummary]] = {}
    rankings: dict[UUID, list[Ranked]] = {}
    for profile in profiles:
        data = ProfileData.model_validate(profile.data)
        saved = searches[profile.user_id]
        filters = [TenderFilters.model_validate(item.filters) for item in saved]
        key = (
            frozenset(_tokens(data)),
            data.preferences.minimum_days_to_close,
            data.financials.contract_limit_inr,
            tuple(f.model_dump_json() for f in filters),
        )
        if key not in pool:
            pool[key] = await _candidates(session, data, saved, now=now)
        rankings[profile.id] = rank_tenders(data, pool[key], filters, now=now)
    ids = {item.tender.id for ranked in rankings.values() for item in ranked}
    if not ids:
        return {p.user_id: [] for p in profiles}
    tenders = {
        t.id: t
        for t in await session.scalars(
            select(Tender).where(Tender.id.in_(ids), Tender.catalog_visible.is_(True))
        )
    }
    releases = await current_releases(session, list(tenders.values()))
    prior: dict[UUID, dict[UUID, EligibilityAssessment]] = {p.id: {} for p in profiles}
    history = await session.scalars(
        select(EligibilityAssessment)
        .where(
            tuple_(EligibilityAssessment.profile_id, EligibilityAssessment.tender_id).in_(
                [(pid, r.tender.id) for pid, ranked_items in rankings.items() for r in ranked_items]
            )
        )
        .distinct(EligibilityAssessment.profile_id, EligibilityAssessment.tender_id)
        .order_by(
            EligibilityAssessment.profile_id,
            EligibilityAssessment.tender_id,
            EligibilityAssessment.created_at.desc(),
            EligibilityAssessment.id.desc(),
        )
    )
    for record in history:
        prior[record.profile_id][record.tender_id] = record
    pages = {}
    for profile in profiles:
        ranked = [item for item in rankings[profile.id] if item.tender.id in tenders]
        pages[profile.user_id] = _page(
            profile, ranked, prior[profile.id], tenders, releases, offset, limit
        )
    return pages


def _page(
    profile: BusinessProfile,
    ranked: list[Ranked],
    prior: dict[UUID, EligibilityAssessment],
    tenders: dict[UUID, Tender],
    releases: dict[UUID, EligibilityRelease],
    offset: int,
    limit: int,
) -> list[Recommendation]:
    output: list[Recommendation] = []
    for item in ranked:
        row = prior.get(item.tender.id)
        result = Result.model_validate(row.result) if row else None
        current = False
        if row and (tender := tenders.get(item.tender.id)) and (release := releases.get(tender.id)):
            current = row.fingerprint == fingerprint(profile, release, tender)
        viewed = _apply_assessment(item, result, current)
        if viewed:
            if release := releases.get(item.tender.id):
                viewed.review_revision = release.revision
                review = RuleSet.model_validate(release.evidence)
                viewed.review_signals.extend(reviewed_signals(review))
                viewed.documents = list(
                    dict.fromkeys(
                        doc
                        for rule in review.rules
                        if rule.source_status == "confirmed"
                        for doc in rule.documents
                    )
                )[:8]
            output.append(viewed)
    return output[offset : offset + limit]


def cache_key(
    user_id: UUID, profile_id: UUID, version: int, signature: str, offset: int, limit: int
) -> str:
    return f"recommendations:{user_id}:{profile_id}:{version}:{signature}:{offset}:{limit}"


async def _cached_page_is_current(
    session: AsyncSession, profile: BusinessProfile, rows: list[Recommendation], *, limit: int
) -> bool:
    ids = {row.tender.id for row in rows}
    if len(rows) > limit or len(ids) != len(rows):
        return False
    if not ids:
        return True
    # A first review can be published without changing the listing. Check for
    # releases alongside the existing visibility query, even on unreviewed pages.
    has_release = (
        select(EligibilityRelease.id).where(EligibilityRelease.tender_id == Tender.id).exists()
    )
    query = tender_rows().add_columns(has_release.label("has_release")).where(Tender.id.in_(ids))
    listings = (await session.execute(query)).mappings().all()
    visible = {row["id"]: TenderSummary.model_validate(row) for row in listings}
    published = {row["id"] for row in listings if row["has_release"]}
    reviewed = {
        row.tender.id: row.review_revision for row in rows if row.review_revision is not None
    }
    if not reviewed.keys() <= published:
        return False
    if published:
        tenders = await session.scalars(
            select(Tender).where(Tender.id.in_(published), Tender.catalog_visible.is_(True))
        )
        releases = await current_releases(session, list(tenders))
        if reviewed != {ident: release.revision for ident, release in releases.items()}:
            return False
    now = datetime.now(UTC)
    minimum_days = ProfileData.model_validate(profile.data).preferences.minimum_days_to_close
    cutoff = now + timedelta(days=minimum_days)
    return all(
        tender == visible.get(tender.id)
        and open_for_recommendation(tender.status, tender.closes_at, now)
        and (tender.closes_at is None or tender.closes_at > cutoff)
        for tender in (row.tender for row in rows)
    )


async def cached_recommendations(
    session: AsyncSession,
    profile: BusinessProfile | None,
    cache: Redis | None,
    settings: Settings,
    *,
    offset: int = 0,
    limit: int = 10,
) -> list[Recommendation]:
    if profile is None:
        return []
    if cache is None:
        return await recommendations(session, profile, offset=offset, limit=limit)
    limit = min(max(limit, 1), PAGE_LIMIT)
    offset = max(offset, 0)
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
    signature = digest(
        (
            "review-v2",
            today(),
            stamp,
            [(item.id, item.updated_at, item.enabled) for item in searches],
        )
    )
    key = cache_key(profile.user_id, profile.id, profile.version, signature, offset, limit)
    try:
        stored = await cache.get(key)
        cached = _RECOMMENDATION_PAGE.validate_json(stored) if stored is not None else None
    except (RedisError, UnicodeDecodeError, ValidationError):
        cached = None
    if cached is not None and await _cached_page_is_current(session, profile, cached, limit=limit):
        return cached
    rows = await recommendations(session, profile, offset=offset, limit=limit)
    try:
        await cache.set(key, _RECOMMENDATION_PAGE.dump_json(rows), ex=settings.cache_default_ttl)
    except RedisError:
        pass
    return rows
