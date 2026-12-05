from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from app.assistant.agent import PROMPT_VERSION, RunResult
from app.assistant.schemas import Answer, Citation, MessageView
from app.core.config import Settings
from app.db.models.assistant import AssistantCitation, AssistantMessage, Conversation
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import DocumentChunk, IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.retrieval.provider import layout, profile


def visible_source(tender: UUID | None) -> tuple[ColumnElement[bool], ...]:
    if tender is not None:
        return (TenderDocument.tender_id == tender,)
    return (
        Tender.catalog_visible.is_(True),
        TenderDocument.assistant_searchable.is_(True),
        TenderDocument.processing_status != "unverified",
    )


async def owned(
    session: AsyncSession,
    user: UUID,
    tender: UUID | None,
    conversation: UUID,
    *,
    lock: bool = False,
) -> Conversation | None:
    request = select(Conversation).where(
        Conversation.id == conversation,
        Conversation.user_id == user,
        Conversation.tender_id == tender,
    )
    if lock:
        request = request.with_for_update()
    row = await session.scalar(request)
    return row


async def reserve(
    session: AsyncSession,
    conversation: Conversation,
    question: str,
    settings: Settings,
) -> tuple[AssistantMessage | None, list[str], str | None]:
    now = datetime.now(UTC)
    await session.execute(
        update(AssistantMessage)
        .where(
            AssistantMessage.conversation_id == conversation.id,
            AssistantMessage.status == "running",
            AssistantMessage.deadline_at <= now,
        )
        .values(status="failed", error_code="interrupted")
    )
    pending = await session.scalar(
        select(AssistantMessage.id)
        .where(
            AssistantMessage.conversation_id == conversation.id,
            AssistantMessage.status == "running",
        )
        .limit(1)
    )
    if pending:
        return None, [], "in_progress"
    count = await session.scalar(
        select(func.count())
        .select_from(AssistantMessage)
        .where(
            AssistantMessage.conversation_id == conversation.id,
        )
    )
    if count is not None and count >= 200:
        return None, [], "conversation_full"
    recent = await session.scalars(
        select(AssistantMessage.question)
        .where(
            AssistantMessage.conversation_id == conversation.id,
            AssistantMessage.status == "completed",
        )
        .order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc())
        .limit(settings.assistant_history_turns)
    )
    row = AssistantMessage(
        conversation_id=conversation.id,
        question=question,
        status="running",
        model=settings.assistant_model,
        prompt_version=PROMPT_VERSION,
        deadline_at=now + timedelta(seconds=settings.assistant_timeout + 10),
    )
    conversation.updated_at = now
    session.add(row)
    await session.flush()
    return row, list(recent), None


def filter_sources(answer: Answer, citations: list[Citation]) -> Answer:
    answer.citations = citations
    allowed = {citation.id for citation in citations}
    removed = False
    for group in (answer.findings, answer.requirements, answer.financial, answer.deadlines):
        original = len(group)
        group[:] = [entry for entry in group if entry.source in allowed]
        removed |= len(group) < original
    if removed:
        answer.answer = (
            "Some cited evidence changed or is unavailable. Ask again for current evidence."
        )
        answer.status = "partially_answered" if citations else "insufficient_evidence"
        answer.conflicts = []
        answer.missing = ["Previously cited evidence is unavailable."]
    return answer


async def redact_opportunities(session: AsyncSession, answers: list[Answer]) -> None:
    ids = {row.id for answer in answers for row in answer.opportunities}
    if not ids:
        return
    visible = set(
        await session.scalars(
            select(Tender.id).where(Tender.id.in_(ids), Tender.catalog_visible.is_(True))
        )
    )
    for answer in answers:
        original = len(answer.opportunities)
        answer.opportunities = [row for row in answer.opportunities if row.id in visible]
        if len(answer.opportunities) < original:
            answer.answer = "Some catalog records are no longer available. Run the search again."
            answer.status = (
                "partially_answered" if answer.opportunities else "insufficient_evidence"
            )


async def finish(
    sessions: async_sessionmaker[AsyncSession],
    message: UUID,
    tender: UUID | None,
    settings: Settings,
    result: RunResult,
) -> Answer | None:
    async with sessions.begin() as session:
        row = await session.scalar(
            select(AssistantMessage)
            .where(
                AssistantMessage.id == message,
                AssistantMessage.status == "running",
            )
            .with_for_update()
        )
        if not row:
            return None
        newer = aliased(DocumentVersion)
        wanted = [citation.chunk_id for citation in result.answer.citations]
        current = (
            (
                await session.execute(
                    select(
                        DocumentChunk.id,
                        DocumentChunk.version_id,
                        TenderDocument.id,
                        DocumentChunk.page_start,
                        DocumentChunk.page_end,
                        DocumentChunk.content,
                        TenderDocument.tender_id,
                    )
                    .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
                    .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
                    .join(IndexJob, IndexJob.version_id == DocumentVersion.id)
                    .join(Tender, Tender.id == TenderDocument.tender_id)
                    .where(
                        *visible_source(tender),
                        DocumentChunk.id.in_(wanted),
                        DocumentVersion.status.in_(("completed", "partial")),
                        IndexJob.chunks_built.is_(True),
                        IndexJob.profile == profile(settings),
                        IndexJob.layout == layout(settings),
                        ~select(newer.id)
                        .where(
                            newer.document_id == DocumentVersion.document_id,
                            newer.version_number > DocumentVersion.version_number,
                        )
                        .exists(),
                    )
                )
            ).all()
            if wanted
            else []
        )
        metadata = {
            chunk: (version, doc, start, end, original, tender_id)
            for chunk, version, doc, start, end, original, tender_id in current
        }
        from app.assistant.evidence import sentences

        valid = []
        for citation in result.answer.citations:
            source = metadata.get(citation.chunk_id)
            if (
                source
                and citation.tender_id == source[5]
                and source[:4]
                == (
                    citation.version_id,
                    citation.document_id,
                    citation.page_start,
                    citation.page_end,
                )
                and citation.passage in sentences(source[4])
            ):
                valid.append(citation)
                session.add(
                    AssistantCitation(
                        message_id=message,
                        reference=citation.id,
                        document_id=citation.document_id,
                        version_id=citation.version_id,
                        snapshot=citation.model_dump(mode="json"),
                    )
                )
        answer = filter_sources(result.answer, valid)
        await redact_opportunities(session, [answer])
        row.status = "completed"
        row.result = answer.model_dump(mode="json", exclude={"citations"})
        row.usage = result.usage
        return answer


async def fail(
    sessions: async_sessionmaker[AsyncSession],
    message: UUID,
    code: str,
    *,
    cancelled: bool = False,
) -> None:
    async with sessions.begin() as session:
        await session.execute(
            update(AssistantMessage)
            .where(
                AssistantMessage.id == message,
                AssistantMessage.status == "running",
            )
            .values(status="cancelled" if cancelled else "failed", error_code=code)
        )


async def history(
    session: AsyncSession,
    conversation: UUID,
    tender: UUID | None,
    offset: int,
) -> list[MessageView]:
    rows = list(
        await session.scalars(
            select(AssistantMessage)
            .where(
                AssistantMessage.conversation_id == conversation,
            )
            .order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc())
            .offset(offset)
            .limit(40)
        )
    )
    citations: dict[UUID, list[Citation]] = defaultdict(list)
    if rows:
        newer = aliased(DocumentVersion)
        outdated = (
            select(newer.id)
            .where(
                newer.document_id == DocumentVersion.document_id,
                newer.version_number > DocumentVersion.version_number,
            )
            .exists()
        )
        stored = await session.execute(
            select(AssistantCitation, outdated.label("outdated"))
            .join(TenderDocument, TenderDocument.id == AssistantCitation.document_id)
            .join(DocumentVersion, DocumentVersion.id == AssistantCitation.version_id)
            .join(Tender, Tender.id == TenderDocument.tender_id)
            .where(
                AssistantCitation.message_id.in_([message.id for message in rows]),
                *visible_source(tender),
            )
        )
        for row, outdated_value in stored:
            citation = Citation.model_validate(row.snapshot)
            if citation.version_id == row.version_id:
                citation.outdated = outdated_value
                citations[row.message_id].append(citation)
    result = [
        MessageView(
            id=row.id,
            question=row.question,
            status=row.status,
            model=row.model,
            created_at=row.created_at,
            error_code=row.error_code,
            answer=filter_sources(
                Answer.model_validate(row.result),
                sorted(citations[row.id], key=lambda item: int(item.id[1:])),
            )
            if row.result
            else None,
        )
        for row in reversed(rows)
    ]
    await redact_opportunities(session, [row.answer for row in result if row.answer is not None])
    return result
