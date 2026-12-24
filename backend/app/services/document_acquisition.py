import asyncio
import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.db.models.document import DocumentAcquisitionState, DocumentVersion
from app.db.models.tender import Tender, TenderDocument, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem_http import (
    ProbeError,
    check_status,
    mime_type,
    transport_error_code,
)
from app.services.document_jobs import parse_pdf
from app.services.document_storage import (
    PDF_MIME,
    S3_PREFIX,
    DocumentError,
    StoredPDF,
    document_storage,
    local_file,
)
from app.services.gem_budget import reserve

DOCUMENT_TYPES = ("bid", "boq", "technical", "corrigendum", "attachment", "conditions")


def reference_url(url: str) -> str:
    parts = urlsplit(url)
    if (
        url != "https://bidplus.gem.gov.in" + parts.path
        or parts.scheme != "https"
        or parts.netloc != "bidplus.gem.gov.in"
        or parts.query
        or parts.fragment
        or not re.fullmatch(r"/(?:showbidDocument|showradocumentPdf)/[0-9]{1,180}", parts.path)
    ):
        raise DocumentError("untrusted_document_reference")
    return url


# A parent bid may also appear on an RA cover. A different RA number is ambiguous.
AUCTION_REFERENCE = re.compile(
    r"(?<!\w)GEM\s*/\s*([0-9]{4})\s*/\s*R\s*/\s*([0-9]{1,180})(?![\w/])",
    re.IGNORECASE | re.ASCII,
)


def check_auction_cover(text: str, expected: str) -> None:
    numbers = {f"GEM/{year}/R/{number}" for year, number in AUCTION_REFERENCE.findall(text)}
    if not numbers:
        raise DocumentError("auction_reference_missing")
    if numbers != {expected}:
        raise DocumentError("auction_reference_mismatch")


async def download_verified(
    url: str,
    settings: Settings,
    *,
    transport: httpx.MockTransport | None = None,
    retry_transport: bool = True,
    budget_engine: AsyncEngine | None = None,
    expected_auction: str | None = None,
) -> StoredPDF:
    if not settings.gem_remote_enabled:
        raise DocumentError("access_disabled")
    verified = reference_url(url)
    if expected_auction is not None and not (
        settings.gem_verify_auction_pdfs
        and settings.gem_budget_ready
        and "/showradocumentPdf/" in verified
    ):
        raise DocumentError("unverified_reference")
    if transport is None and not settings.gem_budget_ready:
        raise DocumentError("source_limits_required")
    if settings.gem_budget_ready and budget_engine is None:
        engine = create_database_engine(settings)
        try:
            return await download_verified(
                verified,
                settings,
                transport=transport,
                retry_transport=retry_transport,
                budget_engine=engine,
                expected_auction=expected_auction,
            )
        finally:
            await engine.dispose()

    storage = await asyncio.to_thread(document_storage, settings)
    temp = settings.serverless_temp_root
    temp.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (
        TemporaryDirectory(dir=temp, prefix=".download-") as directory,
        (Path(directory) / "download.pdf").open("x+b") as staged,
    ):
        for attempt in range(2 if retry_transport else 1):
            if not settings.gem_remote_enabled:
                raise DocumentError("access_disabled")
            try:
                if budget_engine is not None:
                    await reserve(budget_engine, settings, document=verified)
                async with (
                    httpx.AsyncClient(
                        trust_env=False,
                        follow_redirects=False,
                        timeout=httpx.Timeout(
                            settings.document_timeout_seconds,
                            connect=min(
                                settings.gem_connect_timeout_seconds,
                                settings.document_timeout_seconds,
                            ),
                        ),
                        transport=transport,
                    ) as client,
                    asyncio.timeout(settings.document_timeout_seconds),
                    client.stream(
                        "GET", verified, headers={"Accept": PDF_MIME, "Accept-Encoding": "identity"}
                    ) as response,
                ):
                    if response.status_code in (404, 410):
                        raise DocumentError("document_unavailable")
                    check_status(response)
                    if mime_type(response) == "text/html":
                        raise ProbeError(
                            "Unexpected HTML document response.", code="access_restricted"
                        )
                    if (
                        response.status_code != 200
                        or mime_type(response) != PDF_MIME
                        or response.headers.get("Content-Encoding", "identity").lower()
                        != "identity"
                    ):
                        raise DocumentError("invalid_document_response")
                    if response.headers.get("Content-Length") == "0":
                        raise DocumentError("empty_document")
                    length = response.headers.get("content-length")
                    if (
                        length
                        and length.isdecimal()
                        and (len(length) > 12 or int(length) > settings.document_max_bytes)
                    ):
                        raise DocumentError("size_limit")
                    size = 0
                    async for chunk in response.aiter_bytes(chunk_size=64 * 1024):
                        size += len(chunk)
                        if size > settings.document_max_bytes:
                            raise DocumentError("size_limit")
                        await asyncio.to_thread(staged.write, chunk)
                    if size == 0:
                        raise DocumentError("empty_document")
                    if length and (not length.isdecimal() or int(length) != size):
                        raise DocumentError("incomplete_document", retryable=True)
                break
            except ProbeError as exc:
                if (
                    exc.code != "unavailable"
                    or exc.retry_after is not None
                    or attempt
                    or not retry_transport
                ):
                    raise
            except (httpx.TransportError, TimeoutError) as exc:
                code = transport_error_code(exc)
                if code.startswith("tls_"):
                    raise DocumentError(code) from None
                if attempt or not retry_transport:
                    raise DocumentError(code, retryable=True) from None
            staged.seek(0)
            staged.truncate()
            await asyncio.sleep(2)
        staged.seek(0)
        if (
            (await asyncio.to_thread(staged.read, 512))
            .lstrip()
            .lower()
            .startswith((b"<!doctype html", b"<html"))
        ):
            raise ProbeError("HTML instead of PDF.", code="access_restricted")
        staged.seek(0)
        check = await parse_pdf(
            settings,
            Path(staged.name),
            Path(directory),
            validate_only=True,
            read_cover=expected_auction is not None,
        )
        if check.status == "failed":
            raise DocumentError(check.error_code or "invalid_pdf")
        if expected_auction is not None:
            cover = check.pages[0] if check.pages else None
            if not cover or cover.page_number != 1 or cover.method != "native":
                raise DocumentError("auction_reference_missing")
            check_auction_cover(cover.normalized_text, expected_auction)
        return await asyncio.to_thread(storage.store, staged, settings.document_max_bytes)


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
        if stored.key.startswith(S3_PREFIX):
            existing.storage_key = stored.key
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
    session: AsyncSession,
    settings: Settings,
    tender_id: UUID,
    document_id: UUID,
    *,
    approved: bool,
    skip_existing: bool = False,
) -> DocumentVersion:
    if not settings.gem_remote_enabled or not approved:
        raise DocumentError("access_disabled")
    if not await session.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtext('tenderpilot:gem-bounded-ingestion'))")
    ):
        raise DocumentError("run_in_progress")
    state = await session.get(DocumentAcquisitionState, "gem")
    if state and (
        state.pause_code or (state.next_request_at and state.next_request_at > datetime.now(UTC))
    ):
        raise DocumentError("source_paused")
    if await session.scalar(select(TenderSource.enabled).where(TenderSource.key == "gem")) is False:
        raise DocumentError("source_disabled")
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
    if skip_existing:
        latest = await session.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document.id)
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        if latest is not None:
            return latest
    stored = await download_verified(document.url, settings)
    return await persist_version(session, document, stored, "source-document.pdf", settings)
