import asyncio
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import delete, exists, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.gemini_quota import embedding_block
from app.core.config import Settings
from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.retrieval import ChunkEmbedding, DocumentChunk, IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.retrieval.chunking import chunk_pages
from app.retrieval.provider import (
    EmbeddingError,
    Embeddings,
    embedding_provider,
    layout,
    profile,
    validate,
)
from app.schemas.documents import ExtractedPage
from app.services.gem_budget import GeMProgress, locked_state
from app.services.ingestion_outcomes import Outcomes

EXTRACTED = ("completed", "partial")
BUSY = ("chunking", "embedding")


@dataclass(frozen=True)
class Claim:
    id: UUID
    version: UUID
    token: UUID
    chunks_built: bool


async def enqueue(
    session: AsyncSession, version: UUID, settings: Settings, *, force: bool = False
) -> UUID | None:
    values = dict(profile=profile(settings), layout=layout(settings))
    statement = insert(IndexJob).values(version_id=version, **values)
    if not force:
        statement = statement.on_conflict_do_nothing(index_elements=[IndexJob.version_id])
    else:
        statement = statement.on_conflict_do_update(
            index_elements=[IndexJob.version_id],
            set_={
                **values,
                "status": "queued",
                "claim": None,
                "attempts": 0,
                "error_code": None,
                "lease_until": None,
                "available_at": datetime.now(UTC),
                "chunks_built": False,
                "chunk_count": 0,
                "embedded_count": 0,
            },
        )
    return await session.scalar(statement.returning(IndexJob.id))


async def claim_one(
    session: AsyncSession, settings: Settings, *, gem_only: bool = False
) -> Claim | None:
    now = datetime.now(UTC)
    expired = IndexJob.status.in_(BUSY) & (IndexJob.lease_until <= now)
    candidate = (IndexJob.profile == profile(settings)) & (IndexJob.layout == layout(settings))
    if gem_only:
        candidate &= IndexJob.version_id.in_(
            select(DocumentVersion.id)
            .join(TenderDocument)
            .join(Tender)
            .where(Tender.source_key == "gem")
        )
    await session.execute(
        update(IndexJob)
        .where(candidate, expired, IndexJob.attempts >= settings.rag_max_attempts)
        .values(status="failed", error_code="lease_expired", claim=None, lease_until=None)
    )
    job = await session.scalar(
        select(IndexJob)
        .join(DocumentVersion, IndexJob.version_id == DocumentVersion.id)
        .where(
            candidate,
            IndexJob.attempts < settings.rag_max_attempts,
            DocumentVersion.status.in_(EXTRACTED),
            or_(expired, (IndexJob.status == "queued") & (IndexJob.available_at <= now)),
        )
        .order_by(IndexJob.available_at, IndexJob.id)
        .limit(1)
        .with_for_update(of=IndexJob, skip_locked=True)
    )
    if job is None:
        return None
    job.status = "embedding" if job.chunks_built else "chunking"
    job.claim = uuid4()
    job.attempts += 1
    job.lease_until = lease(settings)
    return Claim(job.id, job.version_id, job.claim, job.chunks_built)


def lease(settings: Settings) -> datetime:
    return datetime.now(UTC) + timedelta(
        seconds=(settings.rag_request_retries + 1) * (settings.rag_request_timeout + 30) + 60
    )


async def locked(session: AsyncSession, claim: Claim) -> IndexJob | None:
    return cast(
        IndexJob | None,
        await session.scalar(
            select(IndexJob)
            .where(IndexJob.id == claim.id, IndexJob.claim == claim.token)
            .with_for_update()
        ),
    )


async def build_chunks(
    sessions: async_sessionmaker[AsyncSession], claim: Claim, settings: Settings
) -> bool:
    async with sessions() as session:
        rows = await session.scalars(
            select(DocumentPage).where(DocumentPage.version_id == claim.version)
        )
        pages = [ExtractedPage.model_validate(row) for row in rows]
    chunks = await asyncio.to_thread(
        chunk_pages, claim.version, pages, settings.rag_chunk_tokens, settings.rag_overlap_tokens
    )
    if not chunks:
        raise EmbeddingError("no_indexable_text")
    async with sessions.begin() as session:
        version = await session.get(DocumentVersion, claim.version, with_for_update=True)
        job = await locked(session, claim)
        if job is None or version is None or version.status not in EXTRACTED:
            return False
        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.version_id == claim.version)
        )
        await session.execute(
            insert(DocumentChunk),
            [{**asdict(chunk), "version_id": claim.version} for chunk in chunks],
        )
        job.chunks_built = True
        job.chunk_count = len(chunks)
        job.embedded_count = 0
        job.status = "embedding"
        job.lease_until = lease(settings)
    return True


async def embed_batch(
    sessions: async_sessionmaker[AsyncSession],
    claim: Claim,
    settings: Settings,
    provider: Embeddings,
) -> bool:
    key = profile(settings)
    async with sessions() as session:
        rows = (
            await session.execute(
                select(DocumentChunk.id, DocumentChunk.digest, DocumentChunk.normalized)
                .where(
                    DocumentChunk.version_id == claim.version,
                    ~exists().where(
                        ChunkEmbedding.chunk_id == DocumentChunk.id,
                        ChunkEmbedding.profile == key,
                    ),
                )
                .order_by(DocumentChunk.ordinal)
                .limit(settings.rag_batch_size)
            )
        ).all()
        documents = {digest: value for _, digest, value in rows}
        by_digest = {}
        if documents:
            existing = (
                await session.execute(
                    select(DocumentChunk.digest, ChunkEmbedding.embedding)
                    .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id)
                    .where(
                        DocumentChunk.version_id == claim.version,
                        DocumentChunk.digest.in_(documents),
                        ChunkEmbedding.profile == key,
                    )
                    .distinct(DocumentChunk.digest)
                    .order_by(DocumentChunk.digest, DocumentChunk.ordinal)
                )
            ).all()
            by_digest = {digest: vector for digest, vector in existing}
    if not rows:
        async with sessions.begin() as session:
            job = await locked(session, claim)
            if job:
                if (
                    await session.scalar(
                        select(Tender.source_key)
                        .select_from(DocumentVersion)
                        .join(TenderDocument)
                        .join(Tender)
                        .where(DocumentVersion.id == claim.version)
                    )
                    == "gem"
                ):
                    state = await locked_state(session)
                    progress = GeMProgress.model_validate(state.coordination)
                    progress.last_indexed = datetime.now(UTC)
                    state.coordination = progress.model_dump(mode="json")
                job.status = "ready"
                job.claim = None
                job.lease_until = None
                job.error_code = None
        return False
    needed = {digest: value for digest, value in documents.items() if digest not in by_digest}
    if needed:
        vectors = validate(
            await provider.batch(list(needed.values())), len(needed), settings.rag_dimensions
        )
        by_digest.update(zip(needed, vectors, strict=True))
    async with sessions.begin() as session:
        job = await locked(session, claim)
        if job is None:
            return False
        statement = (
            insert(ChunkEmbedding)
            .values(
                [
                    {
                        "chunk_id": ident,
                        "profile": key,
                        "model": settings.rag_model,
                        "dimensions": settings.rag_dimensions,
                        "embedding": by_digest[digest],
                    }
                    for ident, digest, _ in rows
                ]
            )
            .on_conflict_do_nothing()
            .returning(ChunkEmbedding.chunk_id)
        )
        job.embedded_count += len((await session.scalars(statement)).all())
        job.lease_until = lease(settings)
    return True


async def process_index(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    provider: Embeddings | None = None,
    *,
    report_errors: bool = False,
    gem_only: bool = False,
    report: Outcomes | None = None,
) -> bool:
    if not settings.rag_enabled or (provider is None and not settings.embedding_available):
        return False
    if provider is None and (blocked := await embedding_block(settings)):
        if report_errors:
            raise EmbeddingError(blocked, retryable=True)
        return False
    async with sessions.begin() as session:
        claim = await claim_one(session, settings, gem_only=gem_only)
    if claim is None:
        return False
    try:
        if claim.chunks_built or await build_chunks(sessions, claim, settings):
            actual = provider if provider is not None else embedding_provider(settings, "worker")
            while await embed_batch(sessions, claim, settings, actual):
                pass
    except EmbeddingError as exc:
        async with sessions.begin() as session:
            job = await locked(session, claim)
            if job:
                quota = settings.rag_provider == "gemini" and exc.code == "embedding_rate_limit"
                if quota:
                    job.attempts = max(0, job.attempts - 1)
                job.status = (
                    "queued"
                    if quota or (exc.retryable and job.attempts < settings.rag_max_attempts)
                    else "failed"
                )
                if report:
                    report.record(job.status, exc.code)
                job.error_code = exc.code
                job.lease_until = None
                job.claim = None
                backoff = datetime.now(UTC) + timedelta(seconds=min(300, 15 * 2**job.attempts))
                resume = exc.not_before
                if quota and resume is None:
                    resume = datetime.now(UTC) + timedelta(
                        seconds=settings.gemini_quota_pause_seconds
                    )
                job.available_at = max(backoff, resume or backoff)
        # Surface the failure only after the retry and claim release have committed.
        if report_errors:
            raise
    if report_errors:
        async with sessions() as session:
            if (
                await session.scalar(select(IndexJob.status).where(IndexJob.id == claim.id))
                != "ready"
            ):
                raise EmbeddingError("lost_claim")
    return True
