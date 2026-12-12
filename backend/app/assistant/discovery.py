"""Structured catalog lookups for clear discovery questions."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.assistant.schemas import Answer, CatalogScope, Opportunity
from app.db.models.tender import Tender, TenderCategory, TenderDocument

CLOSING = re.compile(
    r"^(?:which|what|find|show(?: me)?)\s+(?:open\s+)?(?:government\s+)?tenders? "
    r"(?:close|closing|due) (?:within|in) (?:the )?(?:next )?(\d{1,2}|seven) days?[?. ]*$",
    re.I,
)
FIND = re.compile(
    r"^(?:(?:please|can you)\s+)?"
    r"(?:tell me(?: about)?|find|show(?: me)?|list|search(?: for)?|get(?: me)?|give me)"
    r"\s+(?:the\s+)?(?:open\s+)?(?:government\s+)?tenders?"
    r"\s+(?:related to|relevant to|about|for|on|regarding)"
    r"\s+(.{2,120}?)(?:\s+in\s+(.{2,60}?))?[?.!\s]*$",
    re.I,
)
FILLER = frozenset(
    {
        "a",
        "an",
        "and",
        "or",
        "the",
        "item",
        "items",
        "good",
        "goods",
        "product",
        "products",
        "supply",
        "supplies",
    }
)


def subject_clause(term: str) -> ColumnElement[bool] | None:
    alternatives: list[ColumnElement[bool]] = []
    for group in re.split(r"\s+or\s+", term.strip(), flags=re.I):
        words = [
            word
            for word in re.findall(r"[A-Za-z0-9]+", group)
            if len(word) >= 2 and word.casefold() not in FILLER
        ]
        if words:
            alternatives.append(and_(*[word_clause(word) for word in words]))
    if not alternatives:
        return None
    return or_(*alternatives)


def word_clause(word: str) -> ColumnElement[bool]:
    forms = {word}
    if len(word) > 4 and word.casefold().endswith("s"):
        forms.add(word[:-1])
    columns = (Tender.title, Tender.description, TenderCategory.name)
    return or_(*[column.icontains(form, autoescape=True) for form in forms for column in columns])


def catalog_answer(opportunities: list[Opportunity]) -> Answer:
    return Answer(
        answer=(
            "These public catalog records match your search. Confirm details in the source notice."
            if opportunities
            else "No public catalog records matched that search."
        ),
        status="answered" if opportunities else "insufficient_evidence",
        opportunities=opportunities,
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
        clause = subject_clause(find[1].strip())
        if clause is None:
            return catalog_answer([])
        query = query.outerjoin(TenderCategory, TenderCategory.id == Tender.category_id).where(
            clause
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
    return catalog_answer(opportunities)
