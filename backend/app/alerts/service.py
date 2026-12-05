"""Saved-tender status and idempotent in-app alert delivery."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Row, Select, delete, literal, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute

from app.accounts.profile import ProfileData
from app.alerts.ranking import rank_tenders
from app.alerts.schemas import PreparationSummary, SavedTenderView
from app.alerts.spec import ALERT_BATCH, ALERT_LOCK, ALERT_TYPES, REMINDER_DAYS
from app.db.models.account import (
    BusinessProfile,
    EligibilityAssessment,
    EligibilityRelease,
    SavedTender,
)
from app.db.models.alerts import (
    AlertScanCursor,
    AlertWatch,
    Notification,
    NotificationPreference,
    SavedSearch,
)
from app.db.models.preparation import PreparationWorkspace
from app.db.models.requirements import LocalAssessment
from app.db.models.tender import Tender, TenderCorrigendum
from app.eligibility.repository import (
    current_releases,
    fingerprint,
    get_profile,
    source_fingerprints,
)
from app.repositories.tenders import search_tenders, tender_rows
from app.schemas.tenders import TenderFilters, TenderSummary

SEARCH_ALERT_PAGE_SIZE = 20
RECOMMENDATION_ALERT_LIMIT = 5
PRIVATE_NOTIFICATION_MESSAGE = "Details for this tender are not available in the public catalog."


def public_href(tender_id: UUID, *, eligibility: bool = False, visible: bool = True) -> str | None:
    if not visible:
        return None
    path = f"/tenders/{tender_id}"
    return path + "/eligibility" if eligibility else path


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _deadline_change_stamp(value: datetime | None) -> str:
    if value is None:
        return "none"
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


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
            message=(
                PRIVATE_NOTIFICATION_MESSAGE if tender_id is not None and href is None else message
            )[:500],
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
                .order_by(
                    LocalAssessment.tender_id,
                    LocalAssessment.created_at.desc(),
                    LocalAssessment.id.desc(),
                )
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
            select(PreparationWorkspace, Tender.title)
            .join(Tender, Tender.id == PreparationWorkspace.tender_id)
            .where(
                PreparationWorkspace.profile_id == profile.id,
                PreparationWorkspace.archived_at.is_(None),
                Tender.catalog_visible.is_(True),
            )
            .order_by(PreparationWorkspace.updated_at.desc())
            .limit(8)
        )
    ).all()
    states = await _preparation(session, profile, [row.tender_id for row, _ in rows])
    return [
        PreparationSummary(
            tender_id=row.tender_id,
            tender_title=title,
            status="needs_reconciliation"
            if states.get(row.tender_id) == "needs_reconciliation"
            else "active",
            href=public_href(row.tender_id),
        )
        for row, title in rows
    ]


async def _scan[T: tuple[Any, ...]](
    session: AsyncSession,
    stream: str,
    query: Select[T],
    keys: tuple[InstrumentedAttribute[UUID], ...],
    position: Callable[[Row[T]], tuple[UUID, ...]],
    batch: int,
) -> Sequence[Row[T]]:
    """Scan on immutable keys and wrap without processing the same parent twice."""
    cursor = await session.get(AlertScanCursor, stream)
    rows: Sequence[Row[T]]
    if cursor is None:
        rows = (await session.execute(query.limit(batch))).all()
    else:
        values = [literal(cursor.after_id)]
        if cursor.after_secondary_id is not None:
            values.append(literal(cursor.after_secondary_id))
        marker = tuple_(*values)
        key = tuple_(*keys)
        rows = (await session.execute(query.where(key > marker).limit(batch))).all()
        if len(rows) < batch:
            wrapped = (
                await session.execute(query.where(key <= marker).limit(batch - len(rows)))
            ).all()
            rows = [*rows, *wrapped]
    if rows:
        first, *rest = position(rows[-1])
        secondary = rest[0] if rest else None
        if cursor is None:
            session.add(
                AlertScanCursor(stream=stream, after_id=first, after_secondary_id=secondary)
            )
        else:
            cursor.after_id, cursor.after_secondary_id = first, secondary
    return rows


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
    if batch <= 0:
        return counts
    counts.update(await _search_alerts(session, batch=batch, now=now))
    counts.update(await _watch_alerts(session, batch=batch, now=now))
    counts.update(await _recommendation_alerts(session, batch=batch, now=now))
    counts.update(await _assessment_alerts(session, batch=batch))
    counts.update(await _preparation_alerts(session, batch=batch))
    return counts


async def _search_alerts(session: AsyncSession, *, batch: int, now: datetime) -> dict[str, int]:
    counts: dict[str, int] = {}
    searches = await _scan(
        session,
        "saved_searches",
        select(SavedSearch)
        .where(SavedSearch.enabled.is_(True), SavedSearch.notify.is_(True))
        .order_by(SavedSearch.id)
        .with_for_update(),
        (SavedSearch.id,),
        lambda row: (row[0].id,),
        batch,
    )
    for (search,) in searches:
        filters = TenderFilters.model_validate(search.filters)
        filters.page = search.next_alert_page
        filters.page_size = SEARCH_ALERT_PAGE_SIZE
        filters.status = filters.status or "active"
        page = await search_tenders(session, filters)
        if page.items and await _enabled(session, search.user_id, "saved_search"):
            # One bounded insert per search page rather than two round trips per match
            # (preference lookup and insert). Uniqueness still handles overlapping searches.
            created = await session.scalars(
                insert(Notification)
                .values(
                    [
                        {
                            "user_id": search.user_id,
                            "type": "saved_search",
                            "title": "A saved search matched a tender",
                            "message": f'"{item.title}" matches your saved search "{search.name}".'[
                                :500
                            ],
                            "tender_id": item.id,
                            "href": public_href(item.id),
                            "dedup_key": f"search:{search.id}:{item.id}",
                        }
                        for item in page.items
                    ]
                )
                .on_conflict_do_nothing(constraint="uq_notifications_user_dedup")
                .returning(Notification.id)
            )
            counts["saved_search"] = counts.get("saved_search", 0) + len(created.all())
        # Scan bookkeeping is not a user edit and should not invalidate recommendation caches.
        await session.execute(
            update(SavedSearch)
            .where(SavedSearch.id == search.id)
            .values(
                last_matched_at=now,
                next_alert_page=page.page + 1 if page.page * page.page_size < page.total else 1,
                updated_at=SavedSearch.updated_at,
            )
        )
    return counts


async def _watch_alerts(session: AsyncSession, *, batch: int, now: datetime) -> dict[str, int]:
    counts: dict[str, int] = {}
    rows = await _scan(
        session,
        "watches",
        select(AlertWatch, Tender, NotificationPreference)
        .join(Tender, Tender.id == AlertWatch.tender_id)
        .outerjoin(NotificationPreference, NotificationPreference.user_id == AlertWatch.user_id)
        .order_by(AlertWatch.user_id, AlertWatch.tender_id),
        (AlertWatch.user_id, AlertWatch.tender_id),
        lambda row: (row[0].user_id, row[0].tender_id),
        batch,
    )
    for watch, tender, preference in rows:
        days = list(preference.reminder_days) if preference else list(REMINDER_DAYS)
        href = public_href(tender.id, visible=tender.catalog_visible)
        if tender.source_status in {"cancelled", "closed"} or (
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
        deadline_changed = watch.closes_at != tender.closes_at
        if deadline_changed and await emit(
            session,
            watch.user_id,
            kind="deadline_changed",
            title="A saved tender deadline changed",
            message=f'The closing time for "{tender.title}" changed.',
            tender_id=tender.id,
            href=href,
            dedup_key=f"deadline-changed:{tender.id}:{_deadline_change_stamp(tender.closes_at)}",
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
        if latest != watch.corrigendum_id or deadline_changed:
            watch.corrigendum_id = latest
            watch.closes_at = tender.closes_at
            watch.updated_at = now
    return counts


async def _recommendation_alerts(
    session: AsyncSession, *, batch: int, now: datetime
) -> dict[str, int]:
    from app.eligibility.recommendations import recommendations

    counts: dict[str, int] = {}
    profiles = await _scan(
        session,
        "profiles",
        select(BusinessProfile).order_by(BusinessProfile.user_id),
        (BusinessProfile.user_id,),
        lambda row: (row[0].user_id,),
        batch,
    )
    for (profile,) in profiles:
        for item in await recommendations(
            session, profile, limit=RECOMMENDATION_ALERT_LIMIT, now=now
        ):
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
    rows = await _scan(
        session,
        "assessments",
        select(EligibilityAssessment, BusinessProfile, Tender)
        .join(BusinessProfile, BusinessProfile.id == EligibilityAssessment.profile_id)
        .join(Tender, Tender.id == EligibilityAssessment.tender_id)
        .where(Tender.catalog_visible.is_(True))
        .distinct(EligibilityAssessment.profile_id, EligibilityAssessment.tender_id)
        .order_by(
            EligibilityAssessment.profile_id,
            EligibilityAssessment.tender_id,
            EligibilityAssessment.created_at.desc(),
            EligibilityAssessment.id.desc(),
        ),
        (EligibilityAssessment.profile_id, EligibilityAssessment.tender_id),
        lambda row: (row[0].profile_id, row[0].tender_id),
        batch,
    )
    if not rows:
        return counts
    tenders = {tender.id: tender for _, _, tender in rows}
    sources = await source_fingerprints(session, list(tenders.values()))
    releases = {
        row.tender_id: row
        for row in await session.scalars(
            select(EligibilityRelease)
            .where(EligibilityRelease.tender_id.in_(tenders))
            .distinct(EligibilityRelease.tender_id)
            .order_by(EligibilityRelease.tender_id, EligibilityRelease.revision.desc())
        )
    }
    for assessment, profile, tender in rows:
        release = releases.get(tender.id)
        if release is None:
            continue
        source = sources[tender.id]
        # A missing current release can itself be a source change. Ignore the assessment's
        # day-dependent fingerprint here so a new calendar day does not emit a notice.
        if (
            assessment.release_id == release.id
            and assessment.profile_version == profile.version
            and release.source_fingerprint == source
        ):
            continue
        if await emit(
            session,
            profile.user_id,
            kind="stale_assessment",
            title="An eligibility assessment needs review",
            message=f'Run the eligibility assessment for "{tender.title}" again.',
            tender_id=tender.id,
            href=public_href(tender.id, eligibility=True),
            dedup_key=(f"stale-assessment:{assessment.id}:{release.id}:{profile.version}:{source}"),
        ):
            counts["stale_assessment"] = counts.get("stale_assessment", 0) + 1
    return counts


async def _preparation_alerts(session: AsyncSession, *, batch: int) -> dict[str, int]:
    counts: dict[str, int] = {}
    rows = await _scan(
        session,
        "preparations",
        select(PreparationWorkspace, Tender, BusinessProfile.user_id)
        .join(Tender, Tender.id == PreparationWorkspace.tender_id)
        .join(BusinessProfile, BusinessProfile.id == PreparationWorkspace.profile_id)
        .where(PreparationWorkspace.archived_at.is_(None))
        .order_by(PreparationWorkspace.id),
        (PreparationWorkspace.id,),
        lambda row: (row[0].id,),
        batch,
    )
    if not rows:
        return counts
    pairs = [(row.profile_id, row.tender_id) for row, _, _ in rows]
    latest = {
        (profile_id, tender_id): ident
        for profile_id, tender_id, ident in (
            await session.execute(
                select(LocalAssessment.profile_id, LocalAssessment.tender_id, LocalAssessment.id)
                .where(tuple_(LocalAssessment.profile_id, LocalAssessment.tender_id).in_(pairs))
                .distinct(LocalAssessment.profile_id, LocalAssessment.tender_id)
                .order_by(
                    LocalAssessment.profile_id,
                    LocalAssessment.tender_id,
                    LocalAssessment.created_at.desc(),
                    LocalAssessment.id.desc(),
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
