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
