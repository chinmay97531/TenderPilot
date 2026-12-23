from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentStatus = Literal["queued", "processing", "completed", "partial", "ocr_required", "failed"]


class ExtractedTable(BaseModel):
    method: Literal["pdfplumber_lines"] = "pdfplumber_lines"
    rows: list[list[str | None]]
    warnings: list[str] = Field(default_factory=list)


class ExtractedPage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    original_text: str
    normalized_text: str
    method: Literal["native", "ocr_required", "blank", "failed"]
    warnings: list[str]
    tables: list[ExtractedTable]


class Extraction(BaseModel):
    status: Literal["completed", "partial", "ocr_required", "failed"]
    page_count: int
    pages: list[ExtractedPage]
    metadata: dict[str, str]
    error_code: str | None = None


class DocumentVersionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_number: int
    original_filename: str
    status: DocumentStatus
    size_bytes: int
    page_count: int | None
    created_at: datetime
    finished_at: datetime | None
    available_at: datetime
    attempts: int
    max_attempts: int
    error_code: str | None
    extractor: str | None


class DocumentInfo(BaseModel):
    id: UUID
    title: str
    document_type: str
    reference_state: Literal["discovered", "verified", "acquired"]
    latest: DocumentVersionInfo | None


class DocumentList(BaseModel):
    items: list[DocumentInfo]
    total: int
    page: int
    page_size: int


class DocumentVersions(BaseModel):
    items: list[DocumentVersionInfo]
    total: int
    page: int
    page_size: int


class ExtractedPages(BaseModel):
    items: list[ExtractedPage]
    total: int
    page: int
    page_size: int


class DocumentMetrics(BaseModel):
    discovered: int
    acquired: int
    queued: int
    processing: int
    completed: int
    partial: int
    failed: int
    ocr_required: int
    extracted_pages: int
    average_processing_seconds: float | None
    next_retry_at: datetime | None


class AcquisitionBatchMetrics(BaseModel):
    documents: int
    reserved_bytes: int
    requests: int
    stored: int
    duplicates: int


class AcquisitionMetrics(BaseModel):
    verified_references: int = 0
    eligible_remaining: int = 0
    total_http_requests: int = 0
    daily_http_requests: int = 0
    daily_request_limit: int = 0
    document_limit: int = 0
    batch_byte_limit: int = 0
    searchable_documents: int = 0
    next_scheduled: datetime | None = None
    last_coordinated: datetime | None = None
    batch: AcquisitionBatchMetrics | None = None
    previous_batch: AcquisitionBatchMetrics | None = None
    enabled: bool
    tenders: int
    discovered: int
    pending_downloads: int
    download_requests: int
    stored_payloads: int
    downloaded: int
    failed_downloads: int
    stored_pdfs: int
    stored_bytes: int
    extracted: int
    pending_embeddings: int
    indexed: int
    searchable_tenders: int
    last_download_attempt: datetime | None = None
    last_download: datetime | None = None
    last_extraction: datetime | None = None
    last_indexed: datetime | None = None
    unverified_links: int = 0
    ocr_required: int = 0
    last_sync: datetime | None
    last_worker: datetime | None
    last_scheduled: datetime | None
    next_request: datetime | None
    pause_reason: str | None
    quota_paused: bool | None
    recent_errors: dict[str, int]
    execution_mode: str = "celery"
    serverless_document_limit: int = 8
    serverless_time_budget_seconds: int = 240
    lease_active: bool = False
    last_serverless_run: dict[str, object] | None = None
