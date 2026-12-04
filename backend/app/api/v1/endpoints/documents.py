from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.v1.endpoints.tenders import Session
from app.core.config import Settings
from app.db.models.tender import Tender
from app.repositories.documents import (
    document_metrics,
    find_document,
    find_version,
    list_documents,
    list_pages,
    list_versions,
)
from app.schemas.documents import DocumentList, DocumentMetrics, DocumentVersions, ExtractedPages
from app.services.document_storage import PDF_MIME, document_storage

router = APIRouter()
Page = Annotated[int, Query(ge=1, le=5000)]
Size = Annotated[int, Query(ge=1, le=10)]


@router.get("/tenders/{tender_id}/documents")
async def documents(
    tender_id: UUID, session: Session, page: Page = 1, page_size: Size = 10
) -> DocumentList:
    if await session.get(Tender, tender_id) is None:
        raise HTTPException(404)
    return await list_documents(session, tender_id, page, page_size)


@router.get("/tenders/{tender_id}/documents/{document_id}/versions")
async def versions(
    tender_id: UUID, document_id: UUID, session: Session, page: Page = 1, page_size: Size = 10
) -> DocumentVersions:
    if await find_document(session, tender_id, document_id) is None:
        raise HTTPException(404)
    return await list_versions(session, document_id, page, page_size)


@router.get("/tenders/{tender_id}/documents/{document_id}/{version_id}/pages")
async def pages(
    tender_id: UUID,
    document_id: UUID,
    version_id: UUID,
    session: Session,
    page: Page = 1,
    page_size: Size = 1,
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> ExtractedPages:
    if await find_version(session, tender_id, document_id, version_id) is None:
        raise HTTPException(404)
    return await list_pages(session, version_id, page, page_size, q.strip() if q else q)


@router.get("/tenders/{tender_id}/documents/{document_id}/{version_id}/content")
async def content(
    request: Request,
    tender_id: UUID,
    document_id: UUID,
    version_id: UUID,
    session: Session,
    download: bool = False,
) -> FileResponse:
    version = await find_version(session, tender_id, document_id, version_id)
    if version is None or version.status not in {"completed", "partial", "ocr_required"}:
        raise HTTPException(404)
    settings: Settings = request.app.state.settings
    path = document_storage(settings).path(version.storage_key)
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(
        path,
        media_type=PDF_MIME,
        filename=version.original_filename,
        content_disposition_type="attachment" if download else "inline",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
            "Referrer-Policy": "no-referrer",
        },
    )


@router.get("/document-metrics")
async def metrics(session: Session) -> DocumentMetrics:
    return await document_metrics(session)
