from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, case, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.tender import (
    Tender,
    TenderCategory,
    TenderCorrigendum,
    TenderDocument,
    TenderSource,
)
from app.schemas.tenders import (
    PublicCorrigendum,
    PublicDocument,
    TenderDetail,
    TenderFilters,
    TenderPage,
    TenderSummary,
)

IST = ZoneInfo("Asia/Kolkata")


def tender_rows() -> Select[Any]:
    status = case(
        (Tender.source_status == "cancelled", "cancelled"),
        (or_(Tender.source_status == "closed", Tender.closes_at <= func.now()), "expired"),
        (or_(Tender.source_status == "open", Tender.closes_at > func.now()), "active"),
        else_="unknown",
    ).label("status")
    return (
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
            Tender.published_on,
            Tender.closes_at,
            Tender.msme_exemption,
            Tender.source_key,
            status,
            TenderCategory.name.label("category"),
            TenderSource.name.label("source_name"),
        )
        .join(TenderSource, TenderSource.key == Tender.source_key)
        .outerjoin(TenderCategory, TenderCategory.id == Tender.category_id)
        .where(Tender.catalog_visible.is_(True))
    )


async def search_tenders(session: AsyncSession, filters: TenderFilters) -> TenderPage:
    query = tender_rows()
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
        (filters.published_from, Tender.published_on, True),
        (filters.published_to, Tender.published_on, False),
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
    if filters.status:
        selected = selected.where(rows.c.status == filters.status)
        count = count.where(rows.c.status == filters.status)

    order = {
        "closing": rows.c.closes_at.asc(),
        "recent": rows.c.published_on.desc(),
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


async def get_tender(session: AsyncSession, tender_id: UUID) -> TenderDetail | None:
    query = tender_rows().add_columns(
        Tender.external_id,
        Tender.description,
        Tender.official_url,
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
            "documents": [PublicDocument.model_validate(document) for document in documents],
            "corrigenda": [PublicCorrigendum.model_validate(item) for item in corrigenda],
        }
    )
