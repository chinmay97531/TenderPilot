"""Build and review private rule candidates without publishing private tender evidence."""

from collections.abc import Iterable
from typing import Literal
from uuid import UUID, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.accounts.schemas import Input
from app.assistant.evidence import AMOUNT, SUSPICIOUS, topics
from app.db.models.document import DocumentVersion
from app.db.models.requirements import RequirementRevision
from app.db.models.retrieval import DocumentChunk, IndexJob
from app.db.models.tender import Tender, TenderCorrigendum, TenderDocument
from app.eligibility.repository import source_fingerprint
from app.eligibility.rules import (
    Category,
    Citation,
    Classification,
    Expression,
    Identifier,
    Rule,
    Short,
)
from app.preparation.spec import PreparationSpec, validate_dependencies
from app.retrieval.chunking import normalize

ReviewState = Literal["evidence_validated", "verified", "needs_review", "conflicting", "rejected"]
METHOD = "assistant-extractive-v1"


class QuoteRef(Input):
    chunk_id: UUID
    passage: str = Field(min_length=8, max_length=900)


class Source(QuoteRef):
    document_id: UUID
    version_id: UUID
    document_name: str
    document_type: str
    page_start: int
    page_end: int
    url: str

    def engine_citation(self) -> Citation:
        return Citation(
            title=self.document_name[:120], url=self.url, page=self.page_start, quote=self.passage
        )


class RuleDraft(Input):
    title: Short
    category: Category
    classification: Classification
    expression: Expression
    exemption: Expression | None = None
    exemption_label: Short | None = None
    documents: list[Short] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def safe_depth(self) -> "RuleDraft":
        def visit(root: Expression, depth: int = 0) -> int:
            if depth > 5:
                raise ValueError("Rule nesting exceeds six levels")
            return 1 + sum(visit(child, depth + 1) for child in root.children)

        if visit(self.expression) + (visit(self.exemption) if self.exemption else 0) > 32:
            raise ValueError("A reviewed rule can contain at most 32 terms")
        return self


class ReviewItem(Input):
    id: Identifier
    state: ReviewState
    title: Short
    sources: list[QuoteRef] = Field(min_length=1, max_length=6)
    exemption_sources: list[QuoteRef] = Field(default_factory=list, max_length=6)
    rule: RuleDraft | None = None
    note: str | None = Field(None, max_length=300)
    preparation: PreparationSpec | None = None

    @model_validator(mode="after")
    def installed_rule(self) -> "ReviewItem":
        if self.state == "verified" and self.rule is None:
            raise ValueError("Verified requirements need an explicit rule")
        if self.preparation is not None and self.state != "verified":
            raise ValueError("Preparation facts require a verified requirement")
        if self.rule and self.rule.exemption and not self.exemption_sources:
            raise ValueError("An exemption needs its own cited passage")
        return self


class ReviewInput(Input):
    based_on: UUID | None = None
    complete: bool = False
    items: list[ReviewItem] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def unique(self) -> "ReviewInput":
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("Requirement IDs must be unique")
        validate_dependencies(
            {
                item.id: item.preparation.dependencies if item.preparation else []
                for item in self.items
                if item.state == "verified"
            }
        )
        return self


class StoredItem(BaseModel):
    id: Identifier
    title: Short
    state: ReviewState
    sources: list[Source]
    exemption_sources: list[Source] = Field(default_factory=list)
    rule: Rule | None = None
    proposed: RuleDraft | None = None
    note: str | None = None
    preparation: PreparationSpec | None = None


class Contents(BaseModel):
    method: str
    model: str | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    complete: bool = False
    items: list[StoredItem]


async def tender_for(session: AsyncSession, tender: UUID, *, lock: bool = False) -> Tender:
    match = await session.get(Tender, tender, with_for_update=lock)
    if match is None:
        raise HTTPException(404)
    return match


async def latest(
    session: AsyncSession, tender: UUID, *, reviewed: bool = False
) -> RequirementRevision | None:
    query = select(RequirementRevision).where(RequirementRevision.tender_id == tender)
    if reviewed:
        query = query.where(RequirementRevision.stage == "reviewed")
    row = await session.scalar(query.order_by(RequirementRevision.revision.desc()).limit(1))
    return row


async def resolve_sources(
    session: AsyncSession, tender: UUID, refs: Iterable[QuoteRef]
) -> dict[tuple[UUID, str], Source]:
    quotes = {(ref.chunk_id, normalize(ref.passage)) for ref in refs}
    if not quotes:
        return {}
    newer = aliased(DocumentVersion)
    rows = (
        await session.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.content,
                DocumentChunk.page_start,
                DocumentChunk.page_end,
                DocumentVersion.id,
                TenderDocument.id,
                TenderDocument.title,
                TenderDocument.document_type,
            )
            .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
            .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
            .join(IndexJob, IndexJob.version_id == DocumentVersion.id)
            .where(
                TenderDocument.tender_id == tender,
                DocumentChunk.id.in_({key for key, _ in quotes}),
                DocumentVersion.status.in_(("completed", "partial")),
                IndexJob.chunks_built.is_(True),
                ~select(newer.id)
                .where(
                    newer.document_id == DocumentVersion.document_id,
                    newer.version_number > DocumentVersion.version_number,
                )
                .exists(),
            )
        )
    ).all()
    lookup = {row[0]: row for row in rows}
    resolved = {}
    for chunk, quote in quotes:
        row = lookup.get(chunk)
        if (
            row is None
            or len(quote) < 8
            or quote not in normalize(row[1])
            or SUSPICIOUS.search(quote)
        ):
            raise HTTPException(422, "Citation is unavailable for the current tender documents")
        _, _, start, end, version, document, name, kind = row
        resolved[chunk, quote] = Source(
            chunk_id=chunk,
            passage=quote,
            document_id=document,
            version_id=version,
            document_name=name,
            document_type=kind,
            page_start=start,
            page_end=end,
            url=f"/development/tenders/{tender}/documents/{document}/{version}?page={start}",
        )
    return resolved


def candidate(source: Source) -> StoredItem:
    ident = uuid5(source.version_id, str(source.chunk_id) + ":" + source.passage)
    detected = topics(source.passage)
    category: Category = "review"
    expression = Expression(op="manual")
    if detected & {"emd", "turnover", "performance security", "payment"}:
        category = "financial"
        amounts = AMOUNT.findall(source.passage)
        if detected == {"emd"} and len(amounts) == 1:
            value, scale = amounts[0]
            unit = {"lakh": "lakh", "crore": "crore"}.get(scale.casefold(), "INR")
            try:
                expression = Expression.model_validate(
                    {
                        "op": "gte",
                        "field": "emd_budget",
                        "value": value.replace(",", ""),
                        "unit": unit,
                    }
                )
            except ValueError:
                pass
    elif "experience" in detected:
        category = "experience"
    elif "technical" in detected:
        category = "technical"
    elif detected & {"certificates", "oem"}:
        category = "certification"
    title = source.passage[:120]
    return StoredItem(
        id=ident.hex,
        title=title,
        state="evidence_validated",
        sources=[source],
        proposed=RuleDraft(
            title=title, category=category, classification="mandatory", expression=expression
        ),
    )


async def complete_sources(session: AsyncSession, tender: UUID) -> bool:
    docs = (
        await session.execute(
            select(TenderDocument.url, DocumentVersion.status, IndexJob.chunks_built)
            .select_from(TenderDocument)
            .outerjoin(DocumentVersion, DocumentVersion.document_id == TenderDocument.id)
            .outerjoin(IndexJob, IndexJob.version_id == DocumentVersion.id)
            .where(TenderDocument.tender_id == tender)
            .distinct(TenderDocument.id)
            .order_by(TenderDocument.id, DocumentVersion.version_number.desc())
        )
    ).all()
    if not docs or any(state != "completed" or not built for _, state, built in docs):
        return False
    amendments = await session.scalars(
        select(TenderCorrigendum.url).where(TenderCorrigendum.tender_id == tender)
    )
    return set(amendments).issubset({url for url, _, _ in docs})


async def save_review(
    session: AsyncSession, tender: Tender, operator: UUID, incoming: ReviewInput
) -> RequirementRevision:
    previous = await latest(session, tender.id)
    if incoming.based_on != (previous.id if previous else None):
        raise HTTPException(409, "The requirement review changed")
    signature = await source_fingerprint(session, tender)
    if previous and previous.source_fingerprint != signature:
        # Allow a new review of a changed source, but never infer completeness from old candidates.
        previous_ids = set()
    else:
        previous_ids = (
            {item.id for item in Contents.model_validate(previous.contents).items}
            if previous
            else set()
        )
    if incoming.complete and not previous_ids.issubset({item.id for item in incoming.items}):
        raise HTTPException(
            422, "Resolve all previous candidates before declaring coverage complete"
        )
    resolved = await resolve_sources(
        session,
        tender.id,
        (ref for item in incoming.items for ref in item.sources + item.exemption_sources),
    )

    def sources(refs: list[QuoteRef]) -> list[Source]:
        return [resolved[ref.chunk_id, normalize(ref.passage)] for ref in refs]

    entries = []
    for item in incoming.items:
        evidence, exemptions = sources(item.sources), sources(item.exemption_sources)
        rule = None
        if item.state == "verified" and item.rule:
            rule = Rule(
                id=item.id,
                **item.rule.model_dump(),
                evidence=[row.engine_citation() for row in evidence],
                exemption_evidence=[row.engine_citation() for row in exemptions],
            )
        entries.append(
            StoredItem(
                id=item.id,
                title=item.title,
                state=item.state,
                sources=evidence,
                exemption_sources=exemptions,
                rule=rule,
                note=item.note,
                preparation=item.preparation,
            )
        )
    complete = (
        incoming.complete
        and all(item.state in {"verified", "rejected"} for item in entries)
        and await complete_sources(session, tender.id)
    )
    result = RequirementRevision(
        tender_id=tender.id,
        reviewer_id=operator,
        revision=previous.revision + 1 if previous else 1,
        stage="reviewed",
        source_fingerprint=signature,
        contents=Contents(
            method="operator-reviewed-v1", complete=complete, items=entries
        ).model_dump(mode="json"),
    )
    session.add(result)
    await session.flush()
    return result
