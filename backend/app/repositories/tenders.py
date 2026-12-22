from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import (
    Boolean,
    Select,
    and_,
    case,
    cast,
    false,
    func,
    literal_column,
    null,
    or_,
    select,
    true,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement
from sqlalchemy.sql.selectable import ScalarSelect

from app.db.models.document import DocumentVersion
from app.db.models.tender import (
    IngestionJob,
    Tender,
    TenderCategory,
    TenderCorrigendum,
    TenderDocument,
    TenderSource,
)
from app.schemas.tenders import (
    CatalogCount,
    CatalogOverview,
    LinkedDocument,
    PublicCorrigendum,
    SourceFreshness,
    TenderDetail,
    TenderFilters,
    TenderPage,
    TenderRelation,
    TenderSummary,
)

IST = ZoneInfo("Asia/Kolkata")


def tender_rows(*, include_private: bool = False) -> Select[Any]:
    status = case(
        (Tender.source_status == "cancelled", "cancelled"),
        (or_(Tender.source_status == "closed", Tender.closes_at <= func.now()), "expired"),
        (or_(Tender.source_status == "open", Tender.closes_at > func.now()), "active"),
        else_="unknown",
    ).label("status")
    # Both GeM adapters historically stored the source start day in published_on.
    gem = Tender.source_key == "gem"
    normalized_type = Tender.tender_type if include_private else null()
    tender_type = case(
        (normalized_type.in_(("bid", "reverse_auction")), normalized_type),
        (and_(gem, Tender.reference_number.regexp_match(r"^GEM/[0-9]{4}/B/[0-9]+$")), "bid"),
        (
            and_(gem, Tender.reference_number.regexp_match(r"^GEM/[0-9]{4}/R/[0-9]+$")),
            "reverse_auction",
        ),
    ).label("tender_type")
    query = (
        select(
            Tender.id,
            Tender.reference_number,
            Tender.title,
            Tender.organization,
            Tender.department,
            Tender.state,
            Tender.city,
            Tender.estimated_value,
            Tender.emd,
            (Tender.ministry if include_private else null()).label("ministry"),
            (Tender.quantity if include_private else null()).label("quantity"),
            tender_type,
            (Tender.is_boq if include_private else cast(null(), Boolean)).label("is_boq"),
            (Tender.is_custom if include_private else cast(null(), Boolean)).label("is_custom"),
            (Tender.is_global if include_private else cast(null(), Boolean)).label("is_global"),
            (Tender.is_high_value if include_private else cast(null(), Boolean)).label(
                "is_high_value"
            ),
            (Tender.starts_at if include_private else null()).label("starts_at"),
            (Tender.parent_reference if include_private else null()).label("parent_reference"),
            Tender.official_url,
            Tender.source_observed_at,
            case((gem, Tender.published_on)).label("starts_on"),
            case((~gem, Tender.published_on)).label("published_on"),
            Tender.closes_at,
            Tender.msme_exemption,
            Tender.source_key,
            status,
            TenderCategory.name.label("category"),
            TenderSource.name.label("source_name"),
        )
        .join(TenderSource, TenderSource.key == Tender.source_key)
        .outerjoin(TenderCategory, TenderCategory.id == Tender.category_id)
    )
    return query if include_private else query.where(Tender.catalog_visible.is_(True))


def _search(filters: TenderFilters, include_private: bool) -> tuple[Select[Any], Select[Any]]:
    query = tender_rows(include_private=include_private)
    if filters.q:
        ts_query = func.websearch_to_tsquery(literal_column("'simple'"), filters.q)
        query = query.where(
            or_(
                and_(func.numnode(ts_query) > 0, Tender.search_vector.bool_op("@@")(ts_query)),
                Tender.reference_number == filters.q.upper(),
            )
        )
    if filters.organization:
        query = query.where(Tender.organization.icontains(filters.organization, autoescape=True))
    if filters.reference:
        query = query.where(Tender.reference_number.icontains(filters.reference, autoescape=True))
    for value, column in (
        (filters.state, Tender.state),
        (filters.city, Tender.city),
        (filters.department, Tender.department),
        (filters.category, TenderCategory.name),
    ):
        if value:
            query = query.where(func.lower(column) == value.lower())

    if filters.source:
        query = query.where(Tender.source_key == filters.source)
    if filters.msme_exemption is not None:
        query = query.where(Tender.msme_exemption == filters.msme_exemption)

    for boundary, field, lower_bound in (
        (filters.min_value, Tender.estimated_value, True),
        (filters.max_value, Tender.estimated_value, False),
        (filters.min_emd, Tender.emd, True),
        (filters.max_emd, Tender.emd, False),
    ):
        if boundary is not None:
            query = query.where(field >= boundary if lower_bound else field <= boundary)

    if filters.imported_from and filters.imported_from > date.min:
        query = query.where(
            Tender.created_at >= datetime.combine(filters.imported_from, time.min, IST)
        )
    if filters.imported_to and filters.imported_to < date.max:
        stop = datetime.combine(filters.imported_to + timedelta(days=1), time.min, IST)
        query = query.where(Tender.created_at < stop)
    if filters.sort == "imported":
        query = query.add_columns(Tender.created_at.label("imported_at"))

    if filters.closing_from or filters.closing_to:
        query = query.where(Tender.closes_at.is_not(None))
    if filters.closing_from and filters.closing_from > date.min:
        start = datetime.combine(filters.closing_from, time.min, IST).astimezone(UTC)
        query = query.where(Tender.closes_at >= start)
    if filters.closing_to and filters.closing_to < date.max:
        end = datetime.combine(filters.closing_to + timedelta(days=1), time.min, IST)
        query = query.where(Tender.closes_at < end.astimezone(UTC))

    rows = query.subquery()
    selected = select(rows)
    count = select(func.count()).select_from(rows)
    for condition in (
        rows.c.is_boq == filters.is_boq if filters.is_boq is not None else None,
        rows.c.is_custom == filters.is_custom if filters.is_custom is not None else None,
        rows.c.status == filters.status if filters.status else None,
        func.lower(rows.c.ministry) == filters.ministry.lower() if filters.ministry else None,
        rows.c.tender_type == filters.tender_type if filters.tender_type else None,
        rows.c.published_on >= filters.published_from if filters.published_from else None,
        rows.c.published_on <= filters.published_to if filters.published_to else None,
    ):
        if condition is not None:
            selected = selected.where(condition)
            count = count.where(condition)

    order = {
        "closing": rows.c.closes_at.asc(),
        "recent": rows.c.published_on.desc(),
        "observed": rows.c.source_observed_at.desc(),
        "value": rows.c.estimated_value.desc(),
    }.get(filters.sort, rows.c.source_observed_at.desc())
    if filters.sort == "imported":
        order = rows.c.imported_at.desc()
    return (
        selected.order_by(order.nulls_last(), rows.c.id).offset(
            (filters.page - 1) * filters.page_size
        ),
        count,
    )


async def search_window(
    session: AsyncSession, filters: TenderFilters
) -> tuple[list[TenderSummary], bool]:
    """Internal public page with a lookahead instead of an exhaustive count."""
    selected, _ = _search(filters, False)
    result = await session.execute(selected.limit(filters.page_size + 1))
    rows = result.mappings().all()
    return [TenderSummary.model_validate(row) for row in rows[: filters.page_size]], len(
        rows
    ) > filters.page_size


async def search_tenders(
    session: AsyncSession, filters: TenderFilters, *, include_private: bool = False
) -> TenderPage:
    selected, count = _search(filters, include_private)
    result = await session.execute(selected.limit(filters.page_size))
    items = [TenderSummary.model_validate(row) for row in result.mappings()]
    total = await session.scalar(count)
    return TenderPage(items=items, total=total or 0, page=filters.page, page_size=filters.page_size)


async def tender_relations(
    session: AsyncSession, tender_id: UUID, kind: str | None
) -> tuple[TenderRelation | None, list[TenderRelation]]:
    tender = await session.get(Tender, tender_id)
    if tender is None or tender.source_key != "gem":
        return None, []
    scope = (Tender.source_key == tender.source_key, Tender.id != tender.id)
    references = select(Tender.id, Tender.reference_number).where(*scope)
    if kind == "reverse_auction" and (tender.parent_provider_id or tender.parent_reference):
        query = references.where(Tender.reference_number.regexp_match(r"^GEM/[0-9]{4}/B/[0-9]+$"))
        if tender.parent_provider_id:
            query = query.where(Tender.provider_external_id == tender.parent_provider_id)
        if tender.parent_reference:
            query = query.where(Tender.reference_number == tender.parent_reference)
        matches = (await session.execute(query.limit(2))).mappings().all()
        return TenderRelation.model_validate(matches[0]) if len(matches) == 1 else None, []
    if kind != "bid":
        return None, []
    compatible_id = (
        or_(
            Tender.parent_provider_id.is_(None),
            Tender.parent_provider_id == tender.provider_external_id,
        )
        if tender.provider_external_id
        else Tender.parent_provider_id.is_(None)
    )
    matching_id = (
        Tender.parent_provider_id == tender.provider_external_id
        if tender.provider_external_id
        else Tender.id.is_(None)
    )
    # Require a matching ID for links without a reference. For a reference-only
    # link, require the reference to be unique across this source.
    unique_reference = (
        await session.scalar(
            select(func.count())
            .select_from(Tender)
            .where(
                Tender.source_key == tender.source_key,
                Tender.reference_number == tender.reference_number,
            )
        )
        == 1
    )
    children = await session.execute(
        references.where(
            Tender.reference_number.regexp_match(r"^GEM/[0-9]{4}/R/[0-9]+$"),
            compatible_id,
            or_(
                Tender.parent_reference.is_(None),
                Tender.parent_reference == tender.reference_number,
            ),
            or_(
                matching_id,
                Tender.parent_reference == tender.reference_number if unique_reference else false(),
            ),
        )
        .order_by(Tender.id)
        .limit(20)
    )
    return None, [TenderRelation.model_validate(row) for row in children.mappings()]


async def get_tender(
    session: AsyncSession, tender_id: UUID, *, include_private: bool = False
) -> TenderDetail | None:
    query = tender_rows(include_private=include_private).add_columns(
        (Tender.parent_provider_id if include_private else null()).label("parent_provider_id"),
        Tender.external_id,
        Tender.description,
        Tender.listing_url,
        Tender.last_synced_at,
    )
    result = await session.execute(query.where(Tender.id == tender_id))
    row = result.mappings().one_or_none()
    if row is None:
        return None

    documents = await session.scalars(
        select(TenderDocument)
        .where(TenderDocument.tender_id == tender_id, TenderDocument.processing_status == "linked")
        .order_by(TenderDocument.id)
    )
    corrigenda = await session.scalars(
        select(TenderCorrigendum)
        .where(TenderCorrigendum.tender_id == tender_id)
        .order_by(TenderCorrigendum.published_on.desc().nulls_last(), TenderCorrigendum.id)
    )
    parent, children = (
        await tender_relations(session, tender_id, row["tender_type"])
        if include_private
        else (None, [])
    )
    return TenderDetail.model_validate(
        {
            **row,
            "parent": parent,
            "reverse_auctions": children,
            "documents": [LinkedDocument.model_validate(document) for document in documents],
            "corrigenda": [PublicCorrigendum.model_validate(item) for item in corrigenda],
        }
    )


FAILURE_THRESHOLD = 3


def repeated_failures(source: ColumnElement[str] | str) -> ScalarSelect[bool]:
    """Only consider the latest three terminal jobs, including rejected rows."""
    recent = (
        select(IngestionJob.status, IngestionJob.records_failed)
        .where(IngestionJob.source_key == source, IngestionJob.status != "running")
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(FAILURE_THRESHOLD)
        .correlate_except(IngestionJob)
        .subquery()
    )
    return (
        select(func.count() == FAILURE_THRESHOLD)
        .where(or_(recent.c.status == "failed", recent.c.records_failed > 0))
        .scalar_subquery()
    )


async def public_freshness(session: AsyncSession) -> list[SourceFreshness]:
    """Bounded aggregate. Job outcomes are source-wide, observations are public only."""
    rows = tender_rows().add_columns(Tender.last_synced_at).subquery()
    coverage = (
        select(
            rows.c.source_key.label("source"),
            func.count().label("total"),
            func.count().filter(rows.c.status == "active").label("active"),
            func.max(rows.c.last_synced_at).label("latest_public_sync"),
            func.min(rows.c.source_observed_at).label("oldest_observation"),
            func.max(rows.c.source_observed_at).label("latest_observation"),
        )
        .group_by(rows.c.source_key)
        .order_by(func.count().desc(), rows.c.source_key)
        .limit(10)
        .subquery()
    )
    latest = (
        select(
            IngestionJob.created_at.label("last_attempt"),
            case(
                (
                    and_(IngestionJob.status == "succeeded", IngestionJob.records_failed > 0),
                    "partial",
                ),
                else_=IngestionJob.status,
            ).label("status"),
        )
        .where(IngestionJob.source_key == coverage.c.source)
        .order_by(IngestionJob.created_at.desc(), IngestionJob.id.desc())
        .limit(1)
        .lateral()
    )
    success = (
        select(func.max(IngestionJob.finished_at))
        .where(
            IngestionJob.source_key == coverage.c.source,
            IngestionJob.status == "succeeded",
            IngestionJob.records_failed == 0,
        )
        .scalar_subquery()
    )
    processed = (
        select(
            func.max(DocumentVersion.finished_at).label("last_document_processed"),
            func.count(Tender.id.distinct()).label("documented_notices"),
        )
        .select_from(DocumentVersion)
        .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .where(
            Tender.catalog_visible.is_(True),
            Tender.source_key == coverage.c.source,
            TenderDocument.processing_status == "linked",
            DocumentVersion.status == "completed",
        )
        .lateral()
    )
    # Daily GeM cron with a half-day grace period. Other feeds default to one day.
    age = case((coverage.c.source == "gem", 36), else_=24)
    statement = (
        select(
            coverage,
            latest.c.last_attempt,
            func.coalesce(latest.c.status, "unknown").label("status"),
            success.label("last_success"),
            func.coalesce(
                and_(
                    latest.c.status == "running",
                    latest.c.last_attempt < func.now() - timedelta(hours=1),
                ),
                False,
            ).label("attempt_overdue"),
            processed.c.last_document_processed,
            processed.c.documented_notices,
            repeated_failures(coverage.c.source).label("repeated_failures"),
            age.label("stale_after_hours"),
            func.coalesce(
                or_(
                    coverage.c.latest_observation < func.now() - age * timedelta(hours=1),
                    coverage.c.latest_observation > func.now() + timedelta(minutes=5),
                ),
                True,
            ).label("stale"),
        )
        .select_from(coverage.outerjoin(latest, true()).join(processed, true()))
        .order_by(coverage.c.total.desc(), coverage.c.source)
    )
    return [
        SourceFreshness.model_validate(row) for row in (await session.execute(statement)).mappings()
    ]


async def catalog_overview(
    session: AsyncSession, *, include_private: bool = False, source_key: str | None = None
) -> CatalogOverview:
    query = tender_rows(include_private=include_private)
    if source_key is not None:
        query = query.where(Tender.source_key == source_key)
    rows = query.subquery()
    counts = (
        (
            await session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(rows.c.is_boq.is_(True)).label("boq"),
                    func.count().filter(rows.c.is_custom.is_(True)).label("custom"),
                    func.count().filter(rows.c.tender_type == "bid").label("bids"),
                    func.count()
                    .filter(rows.c.tender_type == "reverse_auction")
                    .label("reverse_auctions"),
                    func.count()
                    .filter(rows.c.status == "active", rows.c.closes_at > func.now())
                    .label("upcoming_deadlines"),
                ).select_from(rows)
            )
        )
        .mappings()
        .one()
    )

    # One grouped scan for the visible facets. Keep PostgreSQL collation for
    # ties and bound the transfer to ten labels per dimension, even on imports.
    dimensions = {
        "sources": rows.c.source_name,
        "departments": rows.c.department,
        "categories": rows.c.category,
    }
    if include_private:
        dimensions["ministries"] = rows.c.ministry
    columns = list(dimensions.values())
    groups = (
        select(
            func.grouping(*columns).label("mask"),
            func.coalesce(*columns).label("label"),
            func.count().label("total"),
        )
        .select_from(rows)
        .group_by(func.grouping_sets(*columns))
        .subquery()
    )
    position = func.row_number().over(
        partition_by=groups.c.mask,
        order_by=(groups.c.total.desc(), groups.c.label),
    )
    ranked = (
        select(groups, position.label("position")).where(groups.c.label.is_not(None)).subquery()
    )
    facets = await session.execute(
        select(ranked).where(ranked.c.position <= 10).order_by(ranked.c.mask, ranked.c.position)
    )
    # GROUPING sets bits for excluded dimensions, rightmost column first.
    full = (1 << len(columns)) - 1
    by_mask = {full ^ (1 << i): name for i, name in enumerate(reversed(dimensions))}
    distribution: dict[str, list[CatalogCount]] = {name: [] for name in dimensions}
    for facet in facets:
        distribution[by_mask[facet.mask]].append(CatalogCount(label=facet.label, count=facet.total))

    recent = await session.execute(
        select(rows).order_by(rows.c.source_observed_at.desc(), rows.c.id).limit(3)
    )
    return CatalogOverview(
        **counts,
        freshness=await public_freshness(session)
        if not include_private and source_key is None
        else [],
        sources=distribution["sources"],
        ministries=distribution.get("ministries", []),
        departments=distribution["departments"],
        categories=distribution["categories"],
        recent=[TenderSummary.model_validate(row) for row in recent.mappings()],
    )
