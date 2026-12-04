from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.tender import TenderDocument
from app.schemas.documents import (
    DocumentInfo,
    DocumentList,
    DocumentMetrics,
    DocumentVersionInfo,
    DocumentVersions,
    ExtractedPage,
    ExtractedPages,
)


async def find_document(
    session: AsyncSession, tender_id: UUID, document_id: UUID
) -> TenderDocument | None:
    result = await session.scalars(
        select(TenderDocument).where(
            TenderDocument.tender_id == tender_id,
            TenderDocument.id == document_id,
        )
    )
    return result.one_or_none()


async def find_version(
    session: AsyncSession, tender_id: UUID, document_id: UUID, version_id: UUID
) -> DocumentVersion | None:
    result = await session.scalars(
        select(DocumentVersion)
        .join(TenderDocument)
        .where(
            TenderDocument.tender_id == tender_id,
            TenderDocument.id == document_id,
            DocumentVersion.id == version_id,
        )
    )
    return result.one_or_none()


async def list_documents(
    session: AsyncSession, tender_id: UUID, page: int, size: int
) -> DocumentList:
    query = select(TenderDocument).where(TenderDocument.tender_id == tender_id)
    documents = list(
        await session.scalars(
            query.order_by(TenderDocument.id).offset((page - 1) * size).limit(size)
        )
    )
    latest = await session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id.in_([doc.id for doc in documents]))
        .distinct(DocumentVersion.document_id)
        .order_by(DocumentVersion.document_id, DocumentVersion.version_number.desc())
    )
    versions = {
        version.document_id: DocumentVersionInfo.model_validate(version) for version in latest
    }
    return DocumentList(
        total=await session.scalar(select(func.count()).select_from(query.subquery())) or 0,
        page=page,
        page_size=size,
        items=[
            DocumentInfo(
                id=doc.id,
                title=doc.title,
                document_type=doc.document_type,
                latest=versions.get(doc.id),
                reference_state="acquired"
                if doc.id in versions
                else ("verified" if doc.processing_status == "linked" else "discovered"),
            )
            for doc in documents
        ],
    )


async def list_versions(
    session: AsyncSession, document_id: UUID, page: int, size: int
) -> DocumentVersions:
    query = select(DocumentVersion).where(DocumentVersion.document_id == document_id)
    rows = await session.scalars(
        query.order_by(DocumentVersion.version_number.desc()).offset((page - 1) * size).limit(size)
    )
    return DocumentVersions(
        items=[DocumentVersionInfo.model_validate(row) for row in rows],
        total=await session.scalar(select(func.count()).select_from(query.subquery())) or 0,
        page=page,
        page_size=size,
    )


async def list_pages(
    session: AsyncSession, version_id: UUID, page: int, size: int, query: str | None
) -> ExtractedPages:
    statement = select(DocumentPage).where(DocumentPage.version_id == version_id)
    if query:
        statement = statement.where(DocumentPage.normalized_text.icontains(query, autoescape=True))
    rows = await session.scalars(
        statement.order_by(DocumentPage.page_number).offset((page - 1) * size).limit(size)
    )
    return ExtractedPages(
        items=[ExtractedPage.model_validate(row) for row in rows],
        total=await session.scalar(select(func.count()).select_from(statement.subquery())) or 0,
        page=page,
        page_size=size,
    )


async def document_metrics(session: AsyncSession) -> DocumentMetrics:
    states = ("queued", "processing", "completed", "partial", "failed", "ocr_required")
    counts = (
        (
            await session.execute(
                select(
                    func.count(func.distinct(DocumentVersion.document_id)).label("acquired"),
                    *(
                        func.count().filter(DocumentVersion.status == state).label(state)
                        for state in states
                    ),
                    func.avg(
                        func.extract(
                            "epoch", DocumentVersion.finished_at - DocumentVersion.started_at
                        )
                    ).label("average_processing_seconds"),
                    func.min(DocumentVersion.available_at)
                    .filter(
                        DocumentVersion.status == "queued",
                        DocumentVersion.attempts > 0,
                        DocumentVersion.available_at > func.now(),
                    )
                    .label("next_retry_at"),
                )
            )
        )
        .mappings()
        .one()
    )
    return DocumentMetrics(
        **counts,
        discovered=await session.scalar(select(func.count()).select_from(TenderDocument)) or 0,
        extracted_pages=await session.scalar(
            select(func.count()).select_from(DocumentPage).where(DocumentPage.method == "native")
        )
        or 0,
    )
