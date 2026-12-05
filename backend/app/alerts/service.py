"""Saved-tender status and idempotent in-app alert delivery."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.accounts.profile import ProfileData
from app.alerts.ranking import rank_tenders
from app.alerts.schemas import PreparationSummary, SavedTenderView
from app.alerts.spec import ALERT_BATCH, ALERT_BEAT_SECONDS, ALERT_LOCK, ALERT_TYPES, REMINDER_DAYS
from app.db.models.account import BusinessProfile, EligibilityAssessment, SavedTender
from app.db.models.alerts import AlertWatch, Notification, NotificationPreference, SavedSearch
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment
from app.db.models.tender import Tender, TenderCorrigendum
from app.eligibility.repository import current_releases, fingerprint, get_profile
from app.repositories.tenders import search_tenders, tender_rows
from app.schemas.tenders import TenderFilters, TenderSummary


def public_href(tender_id: UUID, *, eligibility: bool = False, visible: bool = True) -> str | None:
    if not visible:
        return None
    path = f"/tenders/{tender_id}"
    return path + "/eligibility" if eligibility else path


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _same_time(left: datetime | None, right: datetime | None) -> bool:
    if left is None or right is None:
        return left is right
    return _stamp(left) == _stamp(right)


def reminder_day(closes_at: datetime, now: datetime, days: list[int]) -> int | None:
    remaining = (closes_at - now).total_seconds() / 86400
    if remaining <= 0:
        return None
    ordered = sorted(set(days))
    chosen = None
    lower = 0
    for upper in ordered:
        if lower < remaining <= upper:
            chosen = upper
        lower = upper
    return chosen


async def track_saved(session: AsyncSession, user_id: UUID, tender: Tender) -> None:
    latest = await session.scalar(
        select(TenderCorrigendum.id)
        .where(TenderCorrigendum.tender_id == tender.id)
        .order_by(TenderCorrigendum.created_at.desc(), TenderCorrigendum.id.desc())
        .limit(1)
    )
    await session.execute(
        insert(AlertWatch)
        .values(
            user_id=user_id,
            tender_id=tender.id,
            closes_at=tender.closes_at,
            corrigendum_id=latest,
        )
        .on_conflict_do_nothing()
    )


async def untrack_saved(session: AsyncSession, user_id: UUID, tender_id: UUID) -> None:
    await session.execute(
        delete(AlertWatch).where(AlertWatch.user_id == user_id, AlertWatch.tender_id == tender_id)
    )


async def _enabled(session: AsyncSession, user_id: UUID, kind: str) -> bool:
    row = await session.get(NotificationPreference, user_id)
    if row is None:
        return True
    return kind in row.enabled_types


async def emit(
    session: AsyncSession,
    user_id: UUID,
    *,
    kind: str,
    title: str,
    message: str,
    tender_id: UUID | None,
    href: str | None,
    dedup_key: str,
) -> bool:
    if kind not in ALERT_TYPES or not await _enabled(session, user_id, kind):
        return False
    result = await session.execute(
        insert(Notification)
        .values(
            user_id=user_id,
            type=kind,
            title=title[:160],
            message=message[:500],
            tender_id=tender_id,
            href=href,
            dedup_key=dedup_key[:200],
        )
        .on_conflict_do_nothing(constraint="uq_notifications_user_dedup")
        .returning(Notification.id)
    )
    return result.scalar_one_or_none() is not None


async def list_saved(
    session: AsyncSession,
    user_id: UUID,
    *,
    offset: int = 0,
    limit: int = 20,
    sort: str = "saved",
    status: str | None = None,
) -> list[SavedTenderView]:
    base = (
        tender_rows()
        .add_columns(SavedTender.created_at.label("saved_at"))
        .join(SavedTender, SavedTender.tender_id == Tender.id)
        .where(SavedTender.user_id == user_id)
    )
    rows = base.subquery()
    selected = select(rows)
    if status:
        selected = selected.where(rows.c.status == status)
    bounded = 100 if sort == "relevance" else limit
    start = 0 if sort == "relevance" else offset
    if sort == "deadline":
        selected = selected.order_by(rows.c.closes_at.asc().nulls_last(), rows.c.id)
    else:
        selected = selected.order_by(rows.c.saved_at.desc(), rows.c.id)
    loaded = (await session.execute(selected.offset(start).limit(bounded))).mappings().all()
    profile = await get_profile(session, user_id)
    identifiers = [row["id"] for row in loaded]
    eligibility = await _eligibility(session, profile, identifiers)
    preparation = await _preparation(session, profile, identifiers)
    relevance = await _relevance(
        session, profile, [TenderSummary.model_validate(row) for row in loaded]
    )
    views = [
        SavedTenderView(
            tender=TenderSummary.model_validate(row),
            saved_at=row["saved_at"],
            eligibility=eligibility.get(row["id"], "not_assessed"),
            preparation=preparation.get(row["id"], "none"),
            relevance=relevance.get(row["id"]),
        )
        for row in loaded
    ]
    if sort == "relevance":
        views.sort(
            key=lambda item: (
                item.relevance is None,
                -(item.relevance or Decimal(0)),
                item.tender.closes_at or datetime.max.replace(tzinfo=UTC),
                str(item.tender.id),
            )
        )
        views = views[offset : offset + limit]
    return views


async def _eligibility(
    session: AsyncSession, profile: BusinessProfile | None, identifiers: list[UUID]
) -> dict[UUID, str]:
    states = dict.fromkeys(identifiers, "not_assessed")
    if profile is None or not identifiers:
        return states
    rows = (
        await session.scalars(
            select(EligibilityAssessment)
            .where(
                EligibilityAssessment.profile_id == profile.id,
                EligibilityAssessment.tender_id.in_(identifiers),
            )
            .distinct(EligibilityAssessment.tender_id)
            .order_by(EligibilityAssessment.tender_id, EligibilityAssessment.created_at.desc())
        )
    ).all()
    tenders = {
        tender.id: tender
        for tender in await session.scalars(select(Tender).where(Tender.id.in_(identifiers)))
    }
    releases = await current_releases(session, list(tenders.values()))
    for row in rows:
        tender = tenders.get(row.tender_id)
        release = releases.get(row.tender_id)
        current = bool(
            tender and release and row.fingerprint == fingerprint(profile, release, tender)
        )
        states[row.tender_id] = "current" if current else "stale"
    return states


async def _preparation(
    session: AsyncSession, profile: BusinessProfile | None, identifiers: list[UUID]
) -> dict[UUID, str]:
    states = dict.fromkeys(identifiers, "none")
    if profile is None or not identifiers:
        return states
    workspaces = (
        await session.scalars(
            select(PreparationWorkspace).where(
                PreparationWorkspace.profile_id == profile.id,
                PreparationWorkspace.tender_id.in_(identifiers),
                PreparationWorkspace.archived_at.is_(None),
            )
        )
    ).all()
    latest = {
        tender_id: ident
        for tender_id, ident in (
            await session.execute(
                select(LocalAssessment.tender_id, LocalAssessment.id)
                .where(
                    LocalAssessment.profile_id == profile.id,
                    LocalAssessment.tender_id.in_(identifiers),
                )
                .distinct(LocalAssessment.tender_id)
                .order_by(LocalAssessment.tender_id, LocalAssessment.created_at.desc())
            )
        ).all()
    }
    for row in workspaces:
        states[row.tender_id] = (
            "active" if latest.get(row.tender_id) == row.assessment_id else "needs_reconciliation"
        )
    return states


async def _relevance(
    session: AsyncSession, profile: BusinessProfile | None, tenders: list[TenderSummary]
) -> dict[UUID, Decimal]:
    if profile is None or not tenders:
        return {}
    searches = list(
        await session.scalars(
            select(SavedSearch).where(
                SavedSearch.user_id == profile.user_id, SavedSearch.enabled.is_(True)
            )
        )
    )
    ranked = rank_tenders(
        ProfileData.model_validate(profile.data),
        tenders,
        [TenderFilters.model_validate(item.filters) for item in searches],
        now=datetime.now(UTC),
    )
    return {item.tender.id: item.relevance for item in ranked}


async def preparation_summaries(
    session: AsyncSession, profile: BusinessProfile | None
) -> list[PreparationSummary]:
    if profile is None:
        return []
    rows = (
        await session.execute(
            select(PreparationWorkspace, Tender.title, Tender.catalog_visible)
            .join(Tender, Tender.id == PreparationWorkspace.tender_id)
            .where(
                PreparationWorkspace.profile_id == profile.id,
                PreparationWorkspace.archived_at.is_(None),
            )
            .order_by(PreparationWorkspace.updated_at.desc())
            .limit(8)
        )
    ).all()
    states = await _preparation(session, profile, [row.tender_id for row, _, _ in rows])
    return [
        PreparationSummary(
            tender_id=row.tender_id,
            tender_title=title,
            status="needs_reconciliation"
            if states.get(row.tender_id) == "needs_reconciliation"
            else "active",
            href=public_href(row.tender_id, visible=visible),
        )
        for row, title, visible in rows
    ]


async def dispatch_alerts(
    sessions: async_sessionmaker[AsyncSession],
    *,
    batch: int = ALERT_BATCH,
    now: datetime | None = None,
) -> dict[str, int]:
    moment = now or datetime.now(UTC)
    async with sessions.begin() as session:
        await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ALERT_LOCK})
        created = await _dispatch(session, batch=batch, now=moment)
    return created


async def _dispatch(session: AsyncSession, *, batch: int, now: datetime) -> dict[str, int]:
    counts = dict.fromkeys(ALERT_TYPES, 0)
    counts.update(await _search_alerts(session, batch=batch, now=now))
    counts.update(await _watch_alerts(session, batch=batch, now=now))
    counts.update(await _recommendation_alerts(session, batch=batch, now=now))
    counts.update(await _assessment_alerts(session, batch=batch))
    counts.update(await _preparation_alerts(session, batch=batch))
    return counts


async def _search_alerts(session: AsyncSession, *, batch: int, now: datetime) -> dict[str, int]:
    counts: dict[str, int] = {}
    searches = (
        await session.scalars(
            select(SavedSearch)
            .where(SavedSearch.enabled.is_(True), SavedSearch.notify.is_(True))
            .order_by(SavedSearch.id)
            .limit(batch)
        )
    ).all()
    for search in searches:
        filters = TenderFilters.model_validate(search.filters)
        filters.page = 1
        filters.page_size = 20
        page = await search_tenders(session, filters)
        for item in page.items:
            if filters.status is None and item.status != "active":
                continue
            if await emit(
                session,
                search.user_id,
                kind="saved_search",
                title="A saved search matched a tender",
                message=f'"{item.title}" matches your saved search "{search.name}".',
                tender_id=item.id,
                href=public_href(item.id),
                dedup_key=f"search:{search.id}:{item.id}",
            ):
                counts["saved_search"] = counts.get("saved_search", 0) + 1
        search.last_matched_at = now
    return counts


async def _watch_alerts(session: AsyncSession, *, batch: int, now: datetime) -> dict[str, int]:
    counts: dict[str, int] = {}
    rows = (
        await session.execute(
            select(AlertWatch, Tender, NotificationPreference)
            .join(Tender, Tender.id == AlertWatch.tender_id)
            .outerjoin(NotificationPreference, NotificationPreference.user_id == AlertWatch.user_id)
            .order_by(AlertWatch.updated_at, AlertWatch.tender_id)
            .limit(batch)
        )
    ).all()
    for watch, tender, preference in rows:
        days = list(preference.reminder_days) if preference else list(REMINDER_DAYS)
        href = public_href(tender.id, visible=tender.catalog_visible)
        if tender.source_status == "cancelled" or (
            tender.closes_at is not None and tender.closes_at <= now
        ):
            status = "cancelled" if tender.source_status == "cancelled" else "expired"
            if await emit(
                session,
                watch.user_id,
                kind="closed",
                title="A saved tender is no longer open",
                message=f'"{tender.title}" is {status}.',
                tender_id=tender.id,
                href=href,
                dedup_key=f"closed:{tender.id}:{status}",
            ):
                counts["closed"] = counts.get("closed", 0) + 1
        elif tender.closes_at is not None:
            day = reminder_day(tender.closes_at, now, days)
            if day is not None and await emit(
                session,
                watch.user_id,
                kind="deadline",
                title="A saved tender is closing",
                message=f'"{tender.title}" closes within {day} days.',
                tender_id=tender.id,
                href=href,
                dedup_key=f"deadline:{tender.id}:{_stamp(tender.closes_at)}:{day}",
            ):
                counts["deadline"] = counts.get("deadline", 0) + 1
        deadline_stamp = _stamp(tender.closes_at) if tender.closes_at else "none"
        if not _same_time(watch.closes_at, tender.closes_at) and await emit(
            session,
            watch.user_id,
            kind="deadline_changed",
            title="A saved tender deadline changed",
            message=f'The closing time for "{tender.title}" changed.',
            tender_id=tender.id,
            href=href,
            dedup_key=f"deadline-changed:{tender.id}:{deadline_stamp}",
        ):
            counts["deadline_changed"] = counts.get("deadline_changed", 0) + 1
        latest = await session.scalar(
            select(TenderCorrigendum.id)
            .where(TenderCorrigendum.tender_id == tender.id)
            .order_by(TenderCorrigendum.created_at.desc(), TenderCorrigendum.id.desc())
            .limit(1)
        )
        if (
            latest
            and latest != watch.corrigendum_id
            and await emit(
                session,
                watch.user_id,
                kind="corrigendum",
                title="A saved tender has a corrigendum",
                message=f'A corrigendum was recorded for "{tender.title}".',
                tender_id=tender.id,
                href=href,
                dedup_key=f"corrigendum:{latest}",
            )
        ):
            counts["corrigendum"] = counts.get("corrigendum", 0) + 1
        if latest != watch.corrigendum_id or not _same_time(watch.closes_at, tender.closes_at):
            watch.corrigendum_id = latest
            watch.closes_at = tender.closes_at
            watch.updated_at = now
    return counts


async def _recommendation_alerts(
    session: AsyncSession, *, batch: int, now: datetime
) -> dict[str, int]:
    from app.eligibility.recommendations import recommendations

    counts: dict[str, int] = {}
    total = await session.scalar(select(func.count()).select_from(BusinessProfile)) or 0
    if not total:
        return counts
    offset = (int(now.timestamp()) // ALERT_BEAT_SECONDS * batch) % total
    profiles = (
        await session.scalars(
            select(BusinessProfile).order_by(BusinessProfile.user_id).offset(offset).limit(batch)
        )
    ).all()
    for profile in profiles:
        for item in await recommendations(session, profile, limit=5):
            if await emit(
                session,
                profile.user_id,
                kind="recommendation",
                title="A tender matches your interests",
                message=f'"{item.tender.title}" matches your interests. {item.reasons[0]}',
                tender_id=item.tender.id,
                href=public_href(item.tender.id),
                dedup_key=f"recommendation:{item.tender.id}",
            ):
                counts["recommendation"] = counts.get("recommendation", 0) + 1
    return counts


async def _assessment_alerts(session: AsyncSession, *, batch: int) -> dict[str, int]:
    counts: dict[str, int] = {}
    rows = (
        await session.execute(
            select(EligibilityAssessment, BusinessProfile, Tender)
            .join(BusinessProfile, BusinessProfile.id == EligibilityAssessment.profile_id)
            .join(Tender, Tender.id == EligibilityAssessment.tender_id)
            .where(Tender.catalog_visible.is_(True))
            .distinct(EligibilityAssessment.profile_id, EligibilityAssessment.tender_id)
            .order_by(
                EligibilityAssessment.profile_id,
                EligibilityAssessment.tender_id,
                EligibilityAssessment.created_at.desc(),
            )
            .limit(batch)
        )
    ).all()
    releases = await current_releases(session, [tender for _, _, tender in rows])
    for assessment, profile, tender in rows:
        release = releases.get(tender.id)
        if release is None:
            continue
        if assessment.release_id == release.id and assessment.profile_version == profile.version:
            continue
        if await emit(
            session,
            profile.user_id,
            kind="stale_assessment",
            title="An eligibility assessment needs review",
            message=f'Run the eligibility assessment for "{tender.title}" again.',
            tender_id=tender.id,
            href=public_href(tender.id, eligibility=True, visible=True),
            dedup_key=(
                f"stale-assessment:{assessment.id}:{release.id}:{profile.version}:"
                f"{release.source_fingerprint}"
            ),
        ):
            counts["stale_assessment"] = counts.get("stale_assessment", 0) + 1
    return counts


async def _preparation_alerts(session: AsyncSession, *, batch: int) -> dict[str, int]:
    counts: dict[str, int] = {}
    rows = (
        await session.execute(
            select(PreparationWorkspace, Tender, BusinessProfile.user_id)
            .join(Tender, Tender.id == PreparationWorkspace.tender_id)
            .join(BusinessProfile, BusinessProfile.id == PreparationWorkspace.profile_id)
            .where(PreparationWorkspace.archived_at.is_(None))
            .order_by(PreparationWorkspace.updated_at)
            .limit(batch)
        )
    ).all()
    if not rows:
        return counts
    pairs = [(row.profile_id, row.tender_id) for row, _, _ in rows]
    latest = {
        (profile_id, tender_id): ident
        for profile_id, tender_id, ident in (
            await session.execute(
                select(LocalAssessment.profile_id, LocalAssessment.tender_id, LocalAssessment.id)
                .where(
                    LocalAssessment.profile_id.in_({profile_id for profile_id, _ in pairs}),
                    LocalAssessment.tender_id.in_({tender_id for _, tender_id in pairs}),
                )
                .distinct(LocalAssessment.profile_id, LocalAssessment.tender_id)
                .order_by(
                    LocalAssessment.profile_id,
                    LocalAssessment.tender_id,
                    LocalAssessment.created_at.desc(),
                )
            )
        ).all()
    }
    for workspace, tender, user_id in rows:
        current = latest.get((workspace.profile_id, workspace.tender_id))
        if current == workspace.assessment_id:
            continue
        marker = current or "missing"
        if await emit(
            session,
            user_id,
            kind="preparation",
            title="A preparation workspace needs reconciliation",
            message=f'Reconcile the preparation workspace for "{tender.title}".',
            tender_id=tender.id,
            href=public_href(tender.id, visible=tender.catalog_visible),
            dedup_key=f"preparation:{workspace.id}:{marker}",
        ):
            counts["preparation"] = counts.get("preparation", 0) + 1
    return counts
