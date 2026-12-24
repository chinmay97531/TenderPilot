import asyncio
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import and_, delete, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.tender import Tender, TenderDocument
from app.retrieval.jobs import EXTRACTED, enqueue
from app.schemas.documents import Extraction
from app.services.document_storage import DocumentError, document_storage
from app.services.ingestion_outcomes import Outcomes

EXTRACTOR = "pdfplumber-v1"


@dataclass(frozen=True)
class Job:
    id: UUID
    claim: UUID
    storage_key: str


async def claim_job(
    session: AsyncSession, settings: Settings, *, gem_only: bool = False
) -> Job | None:
    now = datetime.now(UTC)

    scope = (
        DocumentVersion.document_id.in_(
            select(TenderDocument.id).join(Tender).where(Tender.source_key == "gem")
        )
        if gem_only
        else true()
    )
    missed = (
        DocumentVersion.status == "processing",
        DocumentVersion.lease_until <= now,
    )
    await session.execute(
        update(DocumentVersion)
        .where(scope, *missed, DocumentVersion.attempts >= DocumentVersion.max_attempts)
        .values(
            status="failed",
            finished_at=now,
            lease_until=None,
            claim=None,
            error_code="lease_expired",
        )
    )
    version = await session.scalar(
        select(DocumentVersion)
        .where(
            scope,
            DocumentVersion.attempts < DocumentVersion.max_attempts,
            or_(
                and_(DocumentVersion.status == "queued", DocumentVersion.available_at <= now),
                and_(*missed),
            ),
        )
        .order_by(DocumentVersion.available_at, DocumentVersion.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if version is None:
        return None
    claim = uuid4()
    version.claim = claim
    version.status = "processing"
    version.started_at = now
    version.lease_until = now + timedelta(seconds=settings.document_timeout_seconds + 60)
    version.attempts += 1
    return Job(version.id, claim, version.storage_key)


async def extract_in_worker(settings: Settings, key: str) -> Extraction:
    root = settings.serverless_temp_root
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=root, prefix=".extract-") as directory:
        path = await asyncio.to_thread(
            lambda: document_storage(settings, key=key).materialize(
                key, Path(directory), settings.document_max_bytes
            )
        )
        return await parse_pdf(settings, path, Path(directory))


async def parse_pdf(
    settings: Settings,
    path: Path,
    scratch: Path,
    *,
    validate_only: bool = False,
    read_cover: bool = False,
) -> Extraction:
    """Run untrusted PDF parsing in a bounded subprocess, including structural preflight."""
    result = scratch / "result.json"
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.services.pdf_extract",
        str(path),
        str(settings.document_max_pages),
        str(settings.document_memory_mb),
        str(settings.document_timeout_seconds),
        str(result),
        *(["--cover" if read_cover else "--validate"] if validate_only else []),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    try:
        async with asyncio.timeout(settings.document_timeout_seconds):
            code = await process.wait()
    except (TimeoutError, asyncio.CancelledError) as exc:
        if process.returncode is None:
            process.kill()
            await process.wait()
        if isinstance(exc, asyncio.CancelledError):
            raise
        raise DocumentError("processing_timeout", retryable=True) from None
    if code or not result.is_file():
        raise DocumentError("extractor_exited", retryable=True)
    try:
        return Extraction.model_validate_json(await asyncio.to_thread(result.read_bytes))
    except ValidationError:
        raise DocumentError("invalid_extraction_result", retryable=True) from None


async def complete(
    session: AsyncSession, job: Job, result: Extraction | None, error: DocumentError | None
) -> bool:
    version = await session.scalar(
        select(DocumentVersion)
        .where(
            DocumentVersion.id == job.id,
            DocumentVersion.claim == job.claim,
        )
        .with_for_update()
    )
    if version is None:
        return False

    now = datetime.now(UTC)
    version.claim = None
    version.lease_until = None
    if error is not None:
        version.error_code = error.code
        if error.retryable and version.attempts < version.max_attempts:
            version.status = "queued"
            version.available_at = now + timedelta(
                seconds=min(300, 5 * 2 ** (version.attempts - 1))
            )
        else:
            version.status = "failed"
            version.finished_at = now
        return True

    assert result is not None
    await session.execute(delete(DocumentPage).where(DocumentPage.version_id == job.id))
    session.add_all(DocumentPage(version_id=job.id, **page.model_dump()) for page in result.pages)
    version.status = result.status
    version.page_count = result.page_count
    version.metadata_fields = result.metadata
    version.extractor = EXTRACTOR
    version.error_code = result.error_code
    version.finished_at = now
    return True


async def process_one(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    report: Outcomes | None = None,
    gem_only: bool = False,
) -> bool:
    async with sessions.begin() as session:
        job = await claim_job(session, settings, gem_only=gem_only)
    if job is None:
        return False
    result = None
    error = None
    try:
        result = await extract_in_worker(settings, job.storage_key)
    except DocumentError as exc:
        error = exc
    except OSError:
        error = DocumentError("worker_io_failure", retryable=True)
    async with sessions.begin() as session:
        completed = await complete(session, job, result, error)
        if (
            completed
            and settings.rag_enabled
            and settings.embedding_available
            and result
            and result.status in EXTRACTED
        ):
            await enqueue(session, job.id, settings, force=True)
        if report:
            if not completed:
                report.record("failed", "lost_claim")
            elif error:
                status = await session.scalar(
                    select(DocumentVersion.status).where(DocumentVersion.id == job.id)
                )
                report.record(status or "failed", error.code)
            elif result:
                if result.status in EXTRACTED:
                    report.completed += 1
                if result.status == "ocr_required" or any(
                    page.method == "ocr_required" for page in result.pages
                ):
                    report.ocr += 1
                if result.status == "failed":
                    report.record("failed", result.error_code or "extraction_failed")
                elif result.status == "partial":
                    report.errors["partial_extraction"] = (
                        report.errors.get("partial_extraction", 0) + 1
                    )
    return True


async def enqueue_again(session: AsyncSession, version_id: UUID, *, reprocess: bool) -> bool:
    allowed = ("failed", "completed", "partial", "ocr_required") if reprocess else ("failed",)
    updated = await session.scalar(
        update(DocumentVersion)
        .where(DocumentVersion.id == version_id, DocumentVersion.status.in_(allowed))
        .values(
            status="queued",
            available_at=datetime.now(UTC),
            attempts=0,
            error_code=None,
            finished_at=None,
            started_at=None,
        )
        .returning(DocumentVersion.id)
    )
    return updated is not None
