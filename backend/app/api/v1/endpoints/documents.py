import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from app.api.v1.endpoints.tenders import Session
from app.core.config import Settings
from app.db.models.tender import Tender
from app.repositories.acquisition_metrics import read_acquisition_metrics
from app.repositories.documents import (
    document_metrics,
    find_document,
    find_version,
    list_documents,
    list_pages,
    list_versions,
)
from app.schemas.documents import (
    AcquisitionMetrics,
    DocumentList,
    DocumentMetrics,
    DocumentVersions,
    ExtractedPages,
)
from app.services.document_storage import PDF_MIME, WORKSPACE, DocumentError, document_storage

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
    root = WORKSPACE / "local-data"
    root.mkdir(exist_ok=True, mode=0o700)
    staged = TemporaryDirectory(dir=root, prefix=".preview-")
    try:
        path = await asyncio.to_thread(
            lambda: document_storage(settings, key=version.storage_key).materialize(
                version.storage_key, Path(staged.name), settings.document_max_bytes
            )
        )
    except DocumentError as exc:
        staged.cleanup()
        raise HTTPException(404 if exc.code == "storage_unavailable" else 503) from None
    except BaseException:
        staged.cleanup()
        raise
    return FileResponse(
        path,
        media_type=PDF_MIME,
        background=BackgroundTask(staged.cleanup),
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


@router.get("/document-acquisition-metrics")
async def acquisition_metrics(request: Request, session: Session) -> AcquisitionMetrics:
    return await read_acquisition_metrics(
        session, request.app.state.settings, request.app.state.cache
    )
