from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import zip_longest
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from app.assistant.schemas import Answer, CatalogScope, Category, Citation, Finding, ProposedAnswer
from app.core.config import Settings
from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.retrieval.chunking import normalize, token_count
from app.retrieval.provider import embedding_provider, layout, profile
from app.retrieval.search import Passage, SearchInput, retrieve

if TYPE_CHECKING:
    from app.eligibility.local_assessment import AccountAssessmentContext
    from app.preparation.assistant import AccountPreparationContext

TOPICS: dict[str, tuple[Category, str]] = {
    "emd": ("financial", r"\bemd\b|earnest money|bid security"),
    "turnover": ("financial", r"turnover|annual sales"),
    "performance security": ("financial", r"bank guarantee|performance security|\bpbg\b"),
    "payment": ("financial", r"payment|invoice|invoic"),
    "experience": (
        "requirements",
        r"experience|past performance|prior contract|new business|newly established",
    ),
    "oem": ("requirements", r"\boem\b|manufacturer authori[sz]ation"),
    "msme": ("requirements", r"\bmsme\b|\bmse\b|udyam|micro enterprise"),
    "startup": ("requirements", r"start[- ]?ups?|dpiit"),
    "exemptions": ("requirements", r"exempt|waiv|relaxation"),
    "certificates": ("requirements", r"certificat|\bbis\b|\biso\b"),
    "technical": ("requirements", r"technical|specification|impeller|stainless|capacity"),
    "delivery": ("deadlines", r"deliver|shipment|dispatch"),
    "submission": ("deadlines", r"submission|deadline|closing date"),
    "warranty": ("requirements", r"warrant|maintenance"),
    "corrigendum": ("findings", r"corrigendum|corrigenda|amendment|revis"),
    "disqualification": ("requirements", r"disqualif|reject|noncompliance"),
    "packaging": ("requirements", r"packaging|packing|cartons?|serial number"),
    "inspection": ("requirements", r"inspection|commissioning"),
}
SUSPICIOUS = re.compile(
    r"ignore (?:all|previous|prior|the) (?:instructions|rules)|"
    r"(?:system|developer) (?:prompt|message)|"
    r"(?:reveal|expose|print|repeat) (?:the )?(?:hidden|internal|system) instructions?|"
    r"(?:^|[.!?:]\s*)(?:report|claim|assert|state|say) [^.!?\n]{0,150}"
    r"without (?:evidence|proof|support)|"
    r"api key|(?:run|execute) (?:a |this )?(?:shell|command|script)|"
    r"(?:fabricate|invent) (?:a |the )?citation|other (?:user|tender).{0,30}(?:data|documents)",
    re.I,
)
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
AMOUNT = re.compile(r"(?:₹|\bINR\s*)\s*([\d,]+(?:\.\d+)?)(?:\s*(lakh|crore))?", re.I)
# Only compare explicitly named closing dates. Opening and publication dates can differ.
CLOSING_DATE = re.compile(
    r"\b(?:submission deadline|closing date|last date (?:for|of) (?:bid )?submission)"
    r"(?:\s+is)?[ :–-]+(\d{1,2})\s+([a-z]{3,9})\s+(20\d{2})\b",
    re.I,
)
STOP = frozenset(
    (
        "a an the what is are does do need must tender how which when much please explain "
        "can tell me about for and of it to in amount rules requirements"
    ).split()
)
BROAD = re.compile(
    r"\b(compar|summar|eligibility|financial obligations|documents do i need|major risks"
    r"|how much money)"
)


# Expand common bidder terminology only for search. Keep cited passages verbatim.
HINDI_TERMS = {
    "जमानत राशि": "earnest money deposit",
    "बयाना राशि": "earnest money deposit",
    "ईएमडी": "EMD",
    "टर्नओवर": "turnover",
    "वार्षिक कारोबार": "annual turnover",
    "पूर्व अनुभव": "prior experience",
}


def expand_terms(text: str) -> str:
    terms = [english for hindi, english in HINDI_TERMS.items() if hindi in text]
    return " ".join([*terms, text])


def topics(value: str) -> set[str]:
    expanded = expand_terms(value)
    return {name for name, (_, pattern) in TOPICS.items() if re.search(pattern, expanded, re.I)}


def sentences(value: str) -> list[str]:
    return [
        normalize(part)
        for part in SENTENCES.split(value)
        if 10 <= len(normalize(part)) <= 900
        and len(normalize(part).split()) >= 4
        and not SUSPICIOUS.search(part)
    ]


def relevant(question: str, quote: str) -> bool:
    if SUSPICIOUS.search(question) or SUSPICIOUS.search(quote):
        return False
    expected = topics(question)
    if expected:
        labels = topics(quote)
        # A deposit amount or tentative relief cannot prove an unconditional waiver.
        if "exemptions" in expected and re.search(
            r"\b(?:guaranteed|unconditional|(?:am|are|do|can) (?:i|we)\b)", question, re.I
        ):
            # A general clause cannot establish a personal entitlement.
            return False
        return bool(expected & labels)
    if BROAD.search(question.casefold()):
        return bool(topics(quote))
    words = set(re.findall(r"\w+", question.casefold())) - STOP
    return bool(words and words <= set(re.findall(r"\w+", quote.casefold())))


def supported_sentences(content: str, question: str, pages: list[str]) -> list[str]:
    """Limit answers to exact extracts on a page of the retrieved document version."""
    return [
        line
        for line in sentences(content)
        if relevant(question, line) and any(line in text for text in pages)
    ]


@dataclass
class EvidenceScope:
    sessions: async_sessionmaker[AsyncSession]
    settings: Settings
    tender_id: UUID | None
    question: str
    external: bool = False
    evidence: dict[str, Passage] = field(default_factory=dict)
    used_tokens: int = 0
    eligibility: AccountAssessmentContext | None = None
    preparation: AccountPreparationContext | None = None
    query_vectors: dict[str, list[float]] = field(default_factory=dict)
    search_completed: bool = False
    catalog_scope: CatalogScope | None = None

    async def coverage(self, session: AsyncSession) -> list[UUID | None]:
        catalog = self.catalog_scope
        if catalog is None or catalog.mode == "all":
            return [self.tender_id]
        if catalog.tender_ids:
            return list(catalog.tender_ids)
        return list(
            await session.scalars(
                select(TenderDocument.tender_id)
                .join(Tender, Tender.id == TenderDocument.tender_id)
                .where(*self.constraints())
                .distinct()
                .order_by(TenderDocument.tender_id)
            )
        )

    def constraints(self) -> tuple[ColumnElement[bool], ...]:
        scope = self.catalog_scope
        if scope is None:
            return (TenderDocument.tender_id == self.tender_id,)
        return (
            Tender.catalog_visible.is_(True),
            TenderDocument.assistant_searchable.is_(True),
            TenderDocument.processing_status != "unverified",
            *([TenderDocument.tender_id.in_(scope.tender_ids)] if scope.tender_ids else []),
            *([TenderDocument.id.in_(scope.document_ids)] if scope.document_ids else []),
        )

    async def search(self, query: str, kind: str | None = None) -> list[dict[str, object]]:
        if SUSPICIOUS.search(query) or len(self.evidence) >= self.settings.assistant_chunk_limit:
            return []
        provider = None
        if self.settings.rag_provider == "mock" or (
            self.external and self.settings.rag_allow_external_queries
        ):
            provider = embedding_provider(self.settings, "search")
        if "disqualification" in topics(query):
            query = "reject rejection disqualification noncompliance " + query
        catalog = self.catalog_scope
        async with self.sessions() as session:
            coverage = await self.coverage(session)
            if not coverage:
                return []
            search = SearchInput(
                query=expand_terms(query.strip())[:360],
                mode="hybrid" if provider else "keyword",
                top_k=max(2, self.settings.assistant_chunk_limit // len(coverage)),
                document_type=kind,
            )
            groups = [
                await retrieve(
                    session,
                    self.settings,
                    tender,
                    search,
                    provider,
                    query_vectors=self.query_vectors,
                    catalog=catalog is not None,
                    documents=(catalog.document_ids or None) if catalog else None,
                )
                for tender in coverage
            ]
            # A chunk can contain reconstructed table separators or normalized whitespace.
            # Check the literal page text before making an extract available to the model.
            keys = {
                (hit.version_id, n)
                for group in groups
                for hit in group
                for n in range(hit.page_start, hit.page_end + 1)
            }
            pages = (
                {
                    (version, n): text
                    for version, n, text in await session.execute(
                        select(
                            DocumentPage.version_id,
                            DocumentPage.page_number,
                            DocumentPage.original_text,
                        ).where(tuple_(DocumentPage.version_id, DocumentPage.page_number).in_(keys))
                    )
                }
                if keys
                else {}
            )
        passages = [item for level in zip_longest(*groups) for item in level if item is not None]
        seen = {item.chunk_id for item in self.evidence.values()}
        results: list[dict[str, object]] = []
        for item in passages:
            if item.chunk_id in seen:
                continue
            permitted = supported_sentences(
                item.content,
                self.question,
                [
                    pages.get((item.version_id, n), "")
                    for n in range(item.page_start, item.page_end + 1)
                ],
            )
            if not permitted:
                continue
            shown = "\n".join(permitted)
            tokens = token_count(shown) + 30
            if (
                self.used_tokens + tokens > self.settings.assistant_context_tokens // 3
                or len(self.evidence) >= self.settings.assistant_chunk_limit
            ):
                break
            self.used_tokens += tokens
            ident = f"E{len(self.evidence) + 1}"
            self.evidence[ident] = item.model_copy(update={"content": shown})
            results.append(
                {
                    "evidence": ident,
                    "text": shown,
                    "type": item.document_type,
                    "tender": item.tender_reference,
                    "pages": [item.page_start, item.page_end],
                }
            )
        return results

    async def metadata(self) -> dict[str, object]:
        if self.tender_id is None and (not self.catalog_scope or self.catalog_scope.mode == "all"):
            return {"scope": "all"}
        async with self.sessions() as session:
            ids = await self.coverage(session)
            statement = select(Tender).where(Tender.id.in_(ids)).order_by(Tender.reference_number)
            if self.catalog_scope is not None:
                statement = statement.where(Tender.catalog_visible.is_(True))
            rows = await session.scalars(statement)
            tenders: list[dict[str, object]] = [
                {
                    "reference": row.reference_number,
                    "title": row.title[:160],
                    "buyer": row.organization,
                    "department": row.department,
                    "closes_at": row.closes_at.isoformat() if row.closes_at else None,
                    "quantity": str(row.quantity) if row.quantity is not None else None,
                    "estimated_value": str(row.estimated_value)
                    if row.estimated_value is not None
                    else None,
                    "emd": str(row.emd) if row.emd is not None else None,
                }
                for row in rows
            ]
        if len(tenders) == 1:
            return tenders[0]
        return {"tenders": tenders}

    async def versions(self) -> list[dict[str, object]]:
        async with self.sessions() as session:
            rows = (
                await session.execute(
                    select(
                        TenderDocument.document_type,
                        DocumentVersion.version_number,
                        DocumentVersion.status,
                        IndexJob.status.label("index_status"),
                    )
                    .join(DocumentVersion, DocumentVersion.document_id == TenderDocument.id)
                    .outerjoin(IndexJob, IndexJob.version_id == DocumentVersion.id)
                    .join(Tender, Tender.id == TenderDocument.tender_id)
                    .where(*self.constraints())
                    .order_by(DocumentVersion.created_at.desc())
                    .limit(16)
                )
            ).mappings()
            return [dict(row) for row in rows]

    async def ready(self) -> bool:
        async with self.sessions() as session:
            newest = (
                select(func.max(DocumentVersion.version_number))
                .where(DocumentVersion.document_id == TenderDocument.id)
                .correlate(TenderDocument)
                .scalar_subquery()
            )
            return bool(
                await session.scalar(
                    select(IndexJob.id)
                    .join(DocumentVersion, IndexJob.version_id == DocumentVersion.id)
                    .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
                    .join(Tender, Tender.id == TenderDocument.tender_id)
                    .where(
                        *self.constraints(),
                        DocumentVersion.status.in_(("completed", "partial")),
                        DocumentVersion.version_number == newest,
                        IndexJob.profile == profile(self.settings),
                        IndexJob.layout == layout(self.settings),
                        IndexJob.chunks_built.is_(True),
                    )
                    .limit(1)
                )
            )


def detect_conflicts(scope: EvidenceScope) -> set[str]:
    amounts: dict[tuple[UUID, str], set[Decimal]] = {}
    units = {"lakh": 100000, "crore": 10000000}
    deadlines: dict[UUID, set[tuple[int, str, str]]] = {}
    qualifiers: dict[tuple[UUID, str], set[bool]] = {}
    for passage in scope.evidence.values():
        for quote in passage.content.splitlines():
            for topic in topics(scope.question) & topics(quote) - {"corrigendum"}:
                if topic == "submission":
                    deadlines.setdefault(passage.tender_id, set()).update(
                        (int(day), month[:3].casefold(), year)
                        for day, month, year in CLOSING_DATE.findall(quote)
                    )
                found = {
                    Decimal(amount.replace(",", "")) * units.get(scale.casefold(), 1)
                    for amount, scale in AMOUNT.findall(quote)
                }
                if len(found) == 1:
                    amounts.setdefault((passage.tender_id, topic), set()).update(found)
                if topic in {"emd", "experience", "msme", "startup", "oem", "exemptions"}:
                    conditional = re.search(
                        r"if|subject to|may claim|eligible|for\s+\w+\s+bidders", quote, re.I
                    )
                    if conditional:
                        continue
                    if re.search(r"not required|not mandatory|optional|waived", quote, re.I):
                        qualifiers.setdefault((passage.tender_id, topic), set()).add(False)
                    elif re.search(r"must|required|mandatory", quote, re.I):
                        qualifiers.setdefault((passage.tender_id, topic), set()).add(True)
    conflicts = {"submission"} if any(len(v) > 1 for v in deadlines.values()) else set()
    return (
        conflicts
        | {topic for (_, topic), values in amounts.items() if len(values) > 1}
        | {topic for (_, topic), values in qualifiers.items() if len(values) > 1}
    )


def validate_answer(scope: EvidenceScope, proposal: ProposedAnswer) -> Answer:
    output = Answer(
        answer="The indexed passages do not establish an answer to this question.",
        status="insufficient_evidence",
        next_actions=["Check the original tender and any published corrigenda."],
        follow_up=["What documents are required?", "What are the submission deadlines?"],
    )
    conflicts = detect_conflicts(scope)
    accepted: set[tuple[str, str]] = set()
    used_topics: set[str] = set()
    picks = [(pick.evidence, normalize(pick.quote)) for pick in proposal.selections]
    if conflicts:
        picks = [
            (ident, quote)
            for ident, row in scope.evidence.items()
            for quote in row.content.splitlines()
            if topics(quote) & conflicts
        ] + picks
    for evidence, quote in picks:
        row = scope.evidence.get(evidence)
        if (
            row is None
            or quote not in row.content.splitlines()
            or not relevant(scope.question, quote)
            or (evidence, quote) in accepted
        ):
            continue
        if len(output.citations) >= 12:
            break
        accepted.add((evidence, quote))
        labels = topics(quote)
        used_topics.update(labels)
        category = next((TOPICS[name][0] for name in TOPICS if name in labels), "findings")
        source = f"C{len(output.citations) + 1}"
        output.citations.append(
            Citation(
                id=source,
                tender_id=row.tender_id,
                tender_title=row.tender_title,
                tender_reference=row.tender_reference,
                version_number=row.version_number,
                section=row.section,
                document_id=row.document_id,
                version_id=row.version_id,
                document_name=row.document_name,
                document_type=row.document_type,
                chunk_id=row.chunk_id,
                page_start=row.page_start,
                page_end=row.page_end,
                passage=quote,
                source_ref=row.source_ref,
            )
        )
        getattr(output, category).append(Finding(text=quote, source=source))
    if not output.citations:
        output.missing = ["A relevant, verifiable clause was not found."]
        return output
    if conflicts:
        output.status = "conflicting_evidence"
        output.answer = (
            "The indexed clauses differ. Confirm which requirement applies before bidding."
        )
        output.conflicts = sorted(conflicts)
    elif missing := (topics(scope.question) - used_topics):
        output.status = "partially_answered"
        output.answer = "The indexed documents establish part of the answer."
        output.missing = sorted(missing)
    else:
        output.status = "answered"
        output.answer = (
            "These cited clauses address your question. Review the source before relying on them."
        )
    return output
