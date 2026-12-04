import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.endpoints.tenders import Session
from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderDocument
from app.repositories.documents import find_version
from app.retrieval.jobs import EXTRACTED, enqueue
from app.retrieval.provider import EmbeddingError, embedding_provider, layout, profile
from app.retrieval.search import Passage, SearchInput, retrieve

router = APIRouter()


class JobStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_id: UUID
    status: str
    chunks_built: bool
    chunk_count: int
    embedded_count: int
    attempts: int
    error_code: str | None


class IndexStatus(BaseModel):
    extraction: str
    job: JobStatus | None


class IndexStats(BaseModel):
    jobs: dict[str, int]
    chunks: int
    embeddings: int


def configuration(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if not settings.rag_enabled:
        raise HTTPException(404)
    return settings


async def version_for(
    session: Session, tender: UUID, document: UUID, version: UUID
) -> DocumentVersion:
    saved = await find_version(session, tender, document, version)
    if saved is None:
        raise HTTPException(404)
    return saved


@router.get("/tenders/{tender_id}/documents/{document_id}/{version_id}/index")
async def status(
    request: Request, tender_id: UUID, document_id: UUID, version_id: UUID, session: Session
) -> IndexStatus:
    settings = configuration(request)
    version = await version_for(session, tender_id, document_id, version_id)
    job = await session.scalar(
        select(IndexJob).where(
            IndexJob.version_id == version_id,
            IndexJob.profile == profile(settings),
            IndexJob.layout == layout(settings),
        )
    )
    return IndexStatus(
        extraction=version.status, job=JobStatus.model_validate(job) if job else None
    )


@router.post("/tenders/{tender_id}/documents/{document_id}/{version_id}/index", status_code=202)
async def reprocess(
    request: Request, tender_id: UUID, document_id: UUID, version_id: UUID, session: Session
) -> IndexStatus:
    settings = configuration(request)
    version = await version_for(session, tender_id, document_id, version_id)
    # Serialize concurrent reprocessing with extraction and with other operator requests.
    await session.refresh(version, with_for_update=True)
    if version.status not in EXTRACTED:
        raise HTTPException(409, "Document extraction is not ready")
    job = await session.scalar(
        select(IndexJob).where(IndexJob.version_id == version.id).with_for_update()
    )
    if (
        job is None
        or job.profile != profile(settings)
        or job.layout != layout(settings)
        or job.status in ("failed", "ready")
    ):
        ident = await enqueue(session, version.id, settings, force=True)
        job = await session.get(IndexJob, ident, populate_existing=True) if ident else None
    result = IndexStatus(
        extraction=version.status, job=JobStatus.model_validate(job) if job else None
    )
    await session.commit()
    return result


@router.get("/tenders/{tender_id}/index/jobs")
async def jobs(
    request: Request,
    tender_id: UUID,
    session: Session,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[JobStatus]:
    configuration(request)
    rows = await session.scalars(
        select(IndexJob)
        .join(DocumentVersion, IndexJob.version_id == DocumentVersion.id)
        .join(TenderDocument, DocumentVersion.document_id == TenderDocument.id)
        .where(TenderDocument.tender_id == tender_id)
        .order_by(IndexJob.created_at.desc(), IndexJob.id)
        .offset(offset)
        .limit(limit)
    )
    return [JobStatus.model_validate(row) for row in rows]


@router.get("/tenders/{tender_id}/index/stats")
async def stats(request: Request, tender_id: UUID, session: Session) -> IndexStats:
    settings = configuration(request)
    rows = (
        await session.execute(
            select(
                IndexJob.status,
                func.count(),
                func.sum(IndexJob.chunk_count),
                func.sum(IndexJob.embedded_count),
            )
            .join(DocumentVersion, IndexJob.version_id == DocumentVersion.id)
            .join(TenderDocument, DocumentVersion.document_id == TenderDocument.id)
            .where(
                TenderDocument.tender_id == tender_id,
                IndexJob.profile == profile(settings),
                IndexJob.layout == layout(settings),
            )
            .group_by(IndexJob.status)
        )
    ).all()
    return IndexStats(
        jobs={state: count for state, count, _, _ in rows},
        chunks=sum(chunks for _, _, chunks, _ in rows),
        embeddings=sum(vectors for _, _, _, vectors in rows),
    )


@router.post("/tenders/{tender_id}/documents/search")
async def search(
    request: Request, tender_id: UUID, options: SearchInput, session: Session
) -> list[Passage]:
    settings = configuration(request)
    if await session.get(Tender, tender_id) is None:
        raise HTTPException(404)
    # Return the lookup connection before a provider call.
    await session.rollback()
    try:
        provider = embedding_provider(settings, "search") if options.mode != "keyword" else None
        async with asyncio.timeout(settings.rag_search_timeout):
            return await retrieve(session, settings, tender_id, options, provider)
    except (TimeoutError, EmbeddingError, SQLAlchemyError):
        raise HTTPException(503, "Document search is temporarily unavailable") from None
