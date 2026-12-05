"""Structured catalog lookups for clear discovery questions."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.schemas import Answer, CatalogScope, Opportunity
from app.db.models.tender import Tender, TenderDocument

CLOSING = re.compile(
    r"^(?:which|what|find|show(?: me)?)\s+(?:open\s+)?(?:government\s+)?tenders? "
    r"(?:close|closing|due) (?:within|in) (?:the )?(?:next )?(\d{1,2}|seven) days?[?. ]*$",
    re.I,
)
FIND = re.compile(
    r"^(?:find|show(?: me)?)\s+(?:open\s+)?(?:government\s+)?tenders? "
    r"(?:related to|for) (.{2,120}?)(?: in (.{2,60}?))?[?. ]*$",
    re.I,
)


async def discover(session: AsyncSession, question: str, scope: CatalogScope) -> Answer | None:
    closing = CLOSING.fullmatch(question)
    find = FIND.fullmatch(question)
    if not closing and not find:
        return None

    query = select(Tender).where(Tender.catalog_visible.is_(True))
    now = datetime.now(UTC)
    query = query.where(
        Tender.source_status.not_in(("closed", "cancelled")),
        or_(Tender.closes_at > now, Tender.closes_at.is_(None)),
    )
    if scope.tender_ids:
        query = query.where(Tender.id.in_(scope.tender_ids))
    if scope.document_ids:
        query = query.where(
            Tender.id.in_(
                select(TenderDocument.tender_id).where(
                    TenderDocument.id.in_(scope.document_ids),
                    TenderDocument.assistant_searchable.is_(True),
                    TenderDocument.processing_status != "unverified",
                )
            )
        )
    if closing:
        value = closing[1].lower()
        days = 7 if value == "seven" else min(max(1, int(value)), 30)
        query = query.where(Tender.closes_at <= now + timedelta(days=days))
    if find:
        term = find[1].strip()
        query = query.where(
            or_(
                Tender.title.icontains(term, autoescape=True),
                Tender.description.icontains(term, autoescape=True),
            )
        )
        if state := find[2]:
            query = query.where(Tender.state.icontains(state.strip(), autoescape=True))
    rows = await session.scalars(
        query.order_by(Tender.closes_at.asc().nulls_last(), Tender.id).limit(10)
    )
    opportunities = [
        Opportunity(
            id=row.id,
            title=row.title,
            reference_number=row.reference_number,
            closes_at=row.closes_at,
        )
        for row in rows
    ]
    return Answer(
        answer=(
            "These public catalog records match your search. Confirm details in the source notice."
            if opportunities
            else "No public catalog records matched that search."
        ),
        status="answered" if opportunities else "insufficient_evidence",
        opportunities=opportunities,
    )
