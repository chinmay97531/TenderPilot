"""Isolated PDF extractor entry point. Invoked only by the document worker."""

import os
import re
import resource
import sys
import unicodedata
from pathlib import Path
from typing import Any

from app.schemas.documents import ExtractedPage, ExtractedTable, Extraction

PAGE_TEXT_LIMIT = 80_000
TOTAL_TEXT_LIMIT = 3_000_000


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in value.split("\n")).strip()


def extract_page(page: Any, number: int, budget: int) -> ExtractedPage:
    warnings: list[str] = []
    tables: list[ExtractedTable] = []
    try:
        original = (page.extract_text() or "").replace("\x00", "")
        if len(original) > min(PAGE_TEXT_LIMIT, budget):
            return ExtractedPage(
                page_number=number,
                original_text="",
                normalized_text="",
                method="failed",
                warnings=["page_text_limit"],
                tables=[],
            )
        normalized = normalize_text(original)
        characters = sum(char.isalnum() for char in normalized)
        if characters < 12 and page.images:
            return ExtractedPage(
                page_number=number,
                original_text=original,
                normalized_text=normalized,
                method="ocr_required",
                warnings=["insufficient_native_text"],
                tables=[],
            )
        # A searchable stamp or short header can mask an otherwise scanned page.
        # Keep the native text. Never silently promote OCR into the retrieval index.
        if characters < 80 and any(
            image.get("width", 0) * image.get("height", 0) >= 0.65 * page.width * page.height
            for image in page.images
        ):
            warnings.append("possible_scan")
    except MemoryError:
        raise
    except Exception:
        return ExtractedPage(
            page_number=number,
            original_text="",
            normalized_text="",
            method="failed",
            warnings=["page_extraction_failed"],
            tables=[],
        )

    try:
        for table in page.extract_tables():
            if len(tables) >= 10 or sum(len(cell or "") for row in table for cell in row) > 40_000:
                warnings.append("table_limit")
                break
            if len(table) >= 2 and all(len(row) >= 2 for row in table):
                tables.append(
                    ExtractedTable(
                        rows=[
                            [cell.replace("\x00", "") if cell is not None else None for cell in row]
                            for row in table
                        ],
                        warnings=["check_cell_boundaries"],
                    )
                )
    except MemoryError:
        raise
    except Exception:
        warnings.append("table_extraction_failed")
    return ExtractedPage(
        page_number=number,
        original_text=original,
        normalized_text=normalized,
        method="native" if normalized else "blank",
        warnings=warnings,
        tables=tables,
    )


def contains_active_content(document: Any) -> bool:
    from pdfminer.psparser import PSLiteral

    forbidden = {
        "JavaScript",
        "JS",
        "AA",
        "Launch",
        "XFA",
        "EmbeddedFiles",
        "RichMedia",
        "SubmitForm",
        "ImportData",
        "GoToR",
    }
    pending: list[Any] = []
    seen: set[int] = set()
    for xref in document.xrefs:
        seen.update(xref.get_objids())
    if len(seen) > 100_000:
        return True
    for object_id in seen:
        pending.append(document.getobj(object_id))
        while pending:
            item = pending.pop()
            if isinstance(item, PSLiteral) and item.name in forbidden:
                return True
            if isinstance(item, dict):
                if forbidden.intersection(item):
                    return True
                pending.extend(item.values())
            elif isinstance(item, (list, tuple)):
                pending.extend(item)
            elif hasattr(item, "attrs"):
                pending.append(item.attrs)
    return False


def extract(
    path: Path,
    max_pages: int,
    memory_mb: int,
    *,
    validate_only: bool = False,
    read_cover: bool = False,
) -> Extraction:
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    from pdfminer.pdfparser import PDFSyntaxError
    from pdfplumber.utils.exceptions import PdfminerException

    pages: list[ExtractedPage] = []
    remaining = TOTAL_TEXT_LIMIT
    try:
        with pdfplumber.open(path) as pdf:
            if contains_active_content(pdf.doc):
                return Extraction(
                    status="failed",
                    page_count=0,
                    pages=[],
                    metadata={},
                    error_code="active_pdf_content",
                )
            count = len(pdf.pages)
            if not 1 <= count <= max_pages:
                return Extraction(
                    status="failed",
                    page_count=count,
                    pages=[],
                    metadata={},
                    error_code="page_limit" if count else "empty_pdf",
                )
            if validate_only:
                if read_cover:
                    pages.append(extract_page(pdf.pages[0], 1, remaining))
                return Extraction(status="completed", page_count=count, pages=pages, metadata={})
            fields = {
                str(key): value.replace("\x00", "")[:300]
                for key, value in pdf.metadata.items()
                if key in {"Title", "Author", "Subject", "CreationDate", "ModDate"}
                and isinstance(value, str)
            }
            for number, page in enumerate(pdf.pages, 1):
                result = extract_page(page, number, remaining)
                remaining -= len(result.original_text)
                pages.append(result)
                page.close()
                peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                if peak * (1024 if sys.platform.startswith("linux") else 1) > memory_mb * 1024**2:
                    raise MemoryError
    except PdfminerException as exc:
        wrapped = exc.args[0] if exc.args else None
        if isinstance(wrapped, MemoryError):
            raise wrapped from exc
        return Extraction(
            status="failed",
            page_count=0,
            pages=[],
            metadata={},
            error_code="encrypted_pdf"
            if isinstance(wrapped, PDFPasswordIncorrect)
            else "invalid_pdf",
        )
    except PDFPasswordIncorrect:
        return Extraction(
            status="failed", page_count=0, pages=[], metadata={}, error_code="encrypted_pdf"
        )
    except (PDFSyntaxError, ValueError, TypeError, IndexError):
        return Extraction(
            status="failed", page_count=0, pages=[], metadata={}, error_code="invalid_pdf"
        )
    native = any(page.method == "native" for page in pages)
    ocr = any(page.method == "ocr_required" for page in pages)
    gaps = any(page.method == "failed" or page.warnings for page in pages)
    if native:
        return Extraction(
            status="partial" if gaps else "completed",
            page_count=count,
            pages=pages,
            metadata=fields,
        )
    if ocr:
        return Extraction(status="ocr_required", page_count=count, pages=pages, metadata=fields)
    return Extraction(
        status="failed",
        page_count=count,
        pages=pages,
        metadata=fields,
        error_code="no_extractable_text",
    )


def main() -> None:
    path, pages, memory, cpu, result_path = sys.argv[1:6]
    memory_bytes = int(memory) * 1024**2
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (int(cpu), int(cpu) + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024**2, 32 * 1024**2))
    try:
        result = extract(
            Path(path),
            int(pages),
            int(memory),
            validate_only=sys.argv[6:] in (["--validate"], ["--cover"]),
            read_cover=sys.argv[6:] == ["--cover"],
        )
    except MemoryError:
        result = Extraction(
            status="failed", page_count=0, pages=[], metadata={}, error_code="memory_limit"
        )
    except Exception:
        result = Extraction(
            status="failed", page_count=0, pages=[], metadata={}, error_code="extraction_failed"
        )
    Path(result_path).write_text(result.model_dump_json(), encoding="utf-8")
    os.chmod(result_path, 0o600)


if __name__ == "__main__":
    main()
