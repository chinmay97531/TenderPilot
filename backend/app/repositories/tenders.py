from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, case, func, literal_column, null, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.tender import (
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
    TenderDetail,
    TenderFilters,
    TenderPage,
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


async def search_tenders(
    session: AsyncSession, filters: TenderFilters, *, include_private: bool = False
) -> TenderPage:
    query = tender_rows(include_private=include_private)
    if filters.q:
        ts_query = func.websearch_to_tsquery(literal_column("'simple'"), filters.q)
        query = query.where(
            or_(
                and_(func.numnode(ts_query) > 0, Tender.search_vector.bool_op("@@")(ts_query)),
                Tender.reference_number == filters.q.upper(),
            )
        )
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
    }[filters.sort]
    result = await session.execute(
        selected.order_by(order.nulls_last(), rows.c.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    items = [TenderSummary.model_validate(row) for row in result.mappings()]
    total = await session.scalar(count)
    return TenderPage(items=items, total=total or 0, page=filters.page, page_size=filters.page_size)


async def get_tender(
    session: AsyncSession, tender_id: UUID, *, include_private: bool = False
) -> TenderDetail | None:
    query = tender_rows(include_private=include_private).add_columns(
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
    return TenderDetail.model_validate(
        {
            **row,
            "documents": [LinkedDocument.model_validate(document) for document in documents],
            "corrigenda": [PublicCorrigendum.model_validate(item) for item in corrigenda],
        }
    )


async def catalog_overview(
    session: AsyncSession, *, include_private: bool = False
) -> CatalogOverview:
    rows = tender_rows(include_private=include_private).subquery()
    counts = (
        (
            await session.execute(
                select(
                    func.count().label("total"),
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

    async def distribution(column: Any) -> list[CatalogCount]:
        count = func.count()
        result = await session.execute(
            select(column, count)
            .where(column.is_not(None))
            .group_by(column)
            .order_by(count.desc(), column)
            .limit(10)
        )
        return [CatalogCount(label=label, count=total) for label, total in result]

    recent = await session.execute(
        select(rows).order_by(rows.c.source_observed_at.desc(), rows.c.id).limit(3)
    )
    return CatalogOverview(
        **counts,
        sources=await distribution(rows.c.source_name),
        ministries=await distribution(rows.c.ministry),
        departments=await distribution(rows.c.department),
        categories=await distribution(rows.c.category),
        recent=[TenderSummary.model_validate(row) for row in recent.mappings()],
    )
