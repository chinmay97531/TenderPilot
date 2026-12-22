"""Local-only English scan candidate. Run in the constrained scan-review image."""

import hashlib
import io
import json
import subprocess
import sys
from typing import Any

import pdfplumber

from app.services.pdf_extract import (
    PAGE_TEXT_LIMIT,
    contains_active_content,
    extract_page,
    normalize_text,
)

MAX_BYTES = 20 * 1024**2


def recognize(page: Any) -> str:
    # Limit pixels before rasterisation and enforce process limits outside the parser.
    if not (0 < page.width <= 1800 and 0 < page.height <= 1800):
        raise ValueError
    raster = io.BytesIO()
    page.to_image(resolution=144).original.save(raster, format="PNG")
    output = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng"],
        input=raster.getvalue(),
        capture_output=True,
        check=True,
        timeout=25,
    )
    text = normalize_text(output.stdout.decode("utf-8").replace("\x00", ""))
    if not 12 <= len(text) <= PAGE_TEXT_LIMIT:
        raise ValueError
    return text


def review(data: bytes, number: int) -> dict[str, object]:
    if not data.startswith(b"%PDF-") or len(data) > MAX_BYTES:
        raise ValueError
    with pdfplumber.open(io.BytesIO(data)) as document:
        if contains_active_content(document.doc) or not 1 <= number <= len(document.pages) <= 1000:
            raise ValueError
        page = document.pages[number - 1]
        source = extract_page(page, number, PAGE_TEXT_LIMIT)
        if source.method != "ocr_required" and "possible_scan" not in source.warnings:
            raise ValueError
        return {
            "sha256": hashlib.sha256(data).hexdigest(),
            "page": number,
            "method": "tesseract_eng_144dpi",
            "review": "candidate",
            "native": source.original_text,
            "text": recognize(page),
        }


if __name__ == "__main__":
    try:
        result = review(sys.stdin.buffer.read(MAX_BYTES + 1), int(sys.argv[1]))
    except Exception:
        raise SystemExit(
            "Unable to review this scan. Check the PDF, page and resource limits."
        ) from None
    print(json.dumps(result))
