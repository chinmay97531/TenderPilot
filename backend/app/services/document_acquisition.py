import asyncio
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentVersion
from app.db.models.tender import Tender, TenderDocument
from app.integrations.tenders.gem_http import ProbeError, check_status, mime_type
from app.services.document_storage import (
    PDF_MIME,
    WORKSPACE,
    DocumentError,
    StoredPDF,
    document_storage,
    local_file,
)

DOCUMENT_TYPES = ("bid", "boq", "technical", "corrigendum", "attachment", "conditions")


def reference_url(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != "bidplus.gem.gov.in"
        or parts.query
        or parts.fragment
        or not re.fullmatch(r"/showbidDocument/[0-9]{1,180}", parts.path)
    ):
        raise DocumentError("untrusted_document_reference")
    return url


async def download_verified(
    url: str, settings: Settings, *, transport: httpx.MockTransport | None = None
) -> StoredPDF:
    verified = reference_url(url)
    storage = document_storage(settings)
    temp = WORKSPACE / "local-data"
    temp.mkdir(exist_ok=True, mode=0o700)
    async with httpx.AsyncClient(
        trust_env=False,
        follow_redirects=False,
        timeout=settings.document_timeout_seconds,
        transport=transport,
    ) as client:
        for attempt in range(2):
            try:
                async with (
                    asyncio.timeout(settings.document_timeout_seconds),
                    client.stream(
                        "GET", verified, headers={"Accept": PDF_MIME, "Accept-Encoding": "identity"}
                    ) as response,
                ):
                    check_status(response)
                    if (
                        response.status_code != 200
                        or mime_type(response) != PDF_MIME
                        or response.headers.get("Content-Encoding", "identity").lower()
                        != "identity"
                    ):
                        raise DocumentError("invalid_document_response")
                    size = 0
                    with TemporaryFile(dir=temp) as staged:
                        async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                            size += len(chunk)
                            if size > settings.document_max_bytes:
                                raise DocumentError("size_limit")
                            await asyncio.to_thread(staged.write, chunk)
                        staged.seek(0)
                        return await asyncio.to_thread(
                            storage.store, staged, settings.document_max_bytes
                        )
            except ProbeError as exc:
                if exc.code != "unavailable" or exc.retry_after is not None or attempt:
                    raise
            except (httpx.NetworkError, httpx.TimeoutException, TimeoutError):
                if attempt:
                    raise DocumentError("document_transport_failed", retryable=True) from None
            await asyncio.sleep(2)
    raise AssertionError("download retry loop ended unexpectedly")


async def persist_version(
    session: AsyncSession,
    document: TenderDocument,
    stored: StoredPDF,
    filename: str,
    settings: Settings,
) -> DocumentVersion:
    # The caller holds a row lock on the owning tender, serializing version numbering.
    existing = await session.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document.id, DocumentVersion.sha256 == stored.checksum
        )
    )
    if existing is not None:
        return existing
    last = await session.scalar(
        select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.document_id == document.id
        )
    )
    version = DocumentVersion(
        document_id=document.id,
        version_number=(last or 0) + 1,
        sha256=stored.checksum,
        storage_key=stored.key,
        size_bytes=stored.size,
        mime_type=PDF_MIME,
        original_filename=filename,
        max_attempts=settings.document_max_attempts,
    )
    session.add(version)
    await session.flush()
    return version


async def import_local(
    session: AsyncSession,
    settings: Settings,
    tender_id: UUID,
    path: Path,
    kind: str,
    title: str | None = None,
) -> DocumentVersion:
    if not await session.scalar(select(Tender.id).where(Tender.id == tender_id).with_for_update()):
        raise DocumentError("tender_not_found")
    source = local_file(path)
    if source.suffix.lower() != ".pdf" or kind not in DOCUMENT_TYPES:
        raise DocumentError("invalid_document_type")
    title = (title or source.stem).strip()
    if not title or len(title) > 240 or len(source.name) > 240:
        raise DocumentError("invalid_document_name")
    url = "local:pdf:" + sha256(f"{kind}:{title}".encode()).hexdigest()
    document = await session.scalar(
        select(TenderDocument).where(
            TenderDocument.tender_id == tender_id, TenderDocument.url == url
        )
    )
    if document is None:
        document = TenderDocument(
            tender_id=tender_id, title=title, url=url, document_type=kind, processing_status="local"
        )
        session.add(document)
        await session.flush()

    def store() -> StoredPDF:
        with source.open("rb") as stream:
            return document_storage(settings).store(stream, settings.document_max_bytes)

    return await persist_version(
        session, document, await asyncio.to_thread(store), source.name, settings
    )


async def import_remote(
    session: AsyncSession, settings: Settings, tender_id: UUID, document_id: UUID, *, approved: bool
) -> DocumentVersion:
    if not approved:
        raise DocumentError("access_disabled")
    if not await session.scalar(
        select(Tender.id)
        .where(Tender.id == tender_id, Tender.source_key == "gem")
        .with_for_update()
    ):
        raise DocumentError("tender_not_found")
    document = await session.scalar(
        select(TenderDocument).where(
            TenderDocument.id == document_id,
            TenderDocument.tender_id == tender_id,
            TenderDocument.processing_status == "linked",
        )
    )
    if document is None:
        raise DocumentError("verified_reference_not_found")
    stored = await download_verified(document.url, settings)
    return await persist_version(session, document, stored, "source-document.pdf", settings)
