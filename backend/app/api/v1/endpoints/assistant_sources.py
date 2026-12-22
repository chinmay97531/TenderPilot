"""Browse and preview explicitly published assistant sources."""

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select

from app.accounts.security import CurrentUser, Session
from app.assistant.repository import visible_source
from app.db.models.document import DocumentVersion
from app.db.models.retrieval import IndexJob
from app.db.models.tender import Tender, TenderCategory, TenderDocument
from app.repositories.documents import list_pages
from app.retrieval.provider import layout, profile
from app.schemas.documents import ExtractedPages
from app.services.document_storage import S3_PREFIX, DocumentError
from app.services.s3_storage import S3DocumentStorage

router = APIRouter(prefix="/assistant/sources", tags=["assistant"])
Offset = Annotated[int, Query(ge=0, le=5000)]


class TenderChoice(BaseModel):
    id: UUID
    title: str
    reference_number: str
    department: str | None
    category: str | None


class DocumentChoice(BaseModel):
    id: UUID
    title: str
    document_type: str
    version_number: int | None
    searchable: bool


@router.get("")
async def tenders(
    user: CurrentUser,
    session: Session,
    q: Annotated[str, Query(max_length=120)] = "",
    offset: Offset = 0,
) -> list[TenderChoice]:
    query = (
        select(
            Tender.id,
            Tender.title,
            Tender.reference_number,
            Tender.department,
            TenderCategory.name.label("category"),
        )
        .outerjoin(TenderCategory, TenderCategory.id == Tender.category_id)
        .where(Tender.catalog_visible.is_(True))
    )
    if q := q.strip():
        columns = (Tender.title, Tender.reference_number, Tender.department, TenderCategory.name)
        query = query.where(or_(*(column.icontains(q, autoescape=True) for column in columns)))
    rows = await session.execute(query.order_by(Tender.id).offset(offset).limit(20))
    return [TenderChoice.model_validate(row) for row in rows.mappings()]


@router.get("/{tender_id}")
async def documents(
    request: Request, tender_id: UUID, user: CurrentUser, session: Session, offset: Offset = 0
) -> list[DocumentChoice]:
    if not await session.scalar(
        select(Tender.id).where(Tender.id == tender_id, Tender.catalog_visible.is_(True))
    ):
        raise HTTPException(404)
    cfg = request.app.state.settings
    latest = (
        select(func.max(DocumentVersion.version_number))
        .where(DocumentVersion.document_id == TenderDocument.id)
        .correlate(TenderDocument)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(
            TenderDocument.id,
            TenderDocument.title,
            TenderDocument.document_type,
            DocumentVersion.version_number,
            func.coalesce(
                IndexJob.chunks_built.is_(True)
                & DocumentVersion.status.in_(("completed", "partial")),
                False,
            ).label("searchable"),
        )
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .outerjoin(
            DocumentVersion,
            and_(
                DocumentVersion.document_id == TenderDocument.id,
                DocumentVersion.version_number == latest,
            ),
        )
        .outerjoin(
            IndexJob,
            and_(
                IndexJob.version_id == DocumentVersion.id,
                IndexJob.profile == profile(cfg),
                IndexJob.layout == layout(cfg),
            ),
        )
        .where(Tender.id == tender_id, *visible_source(None))
        .order_by(TenderDocument.id)
        .offset(offset)
        .limit(20)
    )
    return [DocumentChoice.model_validate(row) for row in rows.mappings()]


class PublishedPages(ExtractedPages):
    download_available: bool


class DownloadURL(BaseModel):
    url: str
    expires_in: int


async def published_version(
    session: Session,
    tender_id: UUID,
    document_id: UUID,
    version_id: UUID,
) -> DocumentVersion:
    version = await session.scalar(
        select(DocumentVersion)
        .join(TenderDocument, TenderDocument.id == DocumentVersion.document_id)
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .where(
            Tender.id == tender_id,
            TenderDocument.id == document_id,
            DocumentVersion.id == version_id,
            DocumentVersion.status.in_(("completed", "partial")),
            *visible_source(None),
        )
    )
    if version is None:
        raise HTTPException(404)
    return version


@router.get("/{tender_id}/{document_id}/{version_id}")
async def preview(
    tender_id: UUID,
    document_id: UUID,
    version_id: UUID,
    user: CurrentUser,
    session: Session,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    q: Annotated[str, Query(max_length=120)] = "",
) -> PublishedPages:
    version = await published_version(session, tender_id, document_id, version_id)
    pages = await list_pages(session, version_id, page, 1, q.strip() or None)
    return PublishedPages(
        **pages.model_dump(), download_available=version.storage_key.startswith(S3_PREFIX)
    )


@router.get("/{tender_id}/{document_id}/{version_id}/download")
async def download(
    request: Request,
    tender_id: UUID,
    document_id: UUID,
    version_id: UUID,
    user: CurrentUser,
    session: Session,
    inline: bool = False,
) -> DownloadURL:
    version = await published_version(session, tender_id, document_id, version_id)
    key = version.storage_key
    if not key.startswith(S3_PREFIX):
        raise HTTPException(404)
    settings = request.app.state.settings
    try:
        url = await asyncio.to_thread(
            lambda: S3DocumentStorage(settings, key=key).download_url(key, inline=inline)
        )
    except DocumentError:
        raise HTTPException(503, "Document download is temporarily unavailable") from None
    return DownloadURL(url=url, expires_in=settings.s3_presigned_url_expiry)
