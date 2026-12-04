import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from typing import Any
from uuid import UUID

PROMPT_VERSION = "phase7-evidence-v1"
SCHEMA_VERSION = "1"
HEADINGS = re.compile(r"^.{3,100}(?::|।)$")
REQUEST_OVERHEAD = 2200


@dataclass(frozen=True)
class SourcePage:
    tender_id: UUID
    document_id: UUID
    version_id: UUID
    version_number: int
    page: int
    text: str
    tables: list[Any]
    warnings: list[str]
    method: str


@dataclass(frozen=True)
class Evidence:
    source: int
    tender_id: UUID
    document_id: UUID
    version_id: UUID
    version_number: int
    page: int
    table: int | None
    section: str | None
    text: str
    warnings: tuple[str, ...]

    @property
    def page_key(self) -> str:
        return f"{self.version_id}:{self.page}"


def blocks(page: SourcePage, max_bytes: int) -> Iterator[Evidence]:
    base = Evidence(
        0,
        page.tender_id,
        page.document_id,
        page.version_id,
        page.version_number,
        page.page,
        None,
        None,
        "",
        tuple(page.warnings),
    )
    heading = None
    parts: list[str] = []
    used_bytes = 0
    for line in page.text.splitlines():
        if not line.strip():
            continue
        size = len(line.encode()) + 1
        new_heading = bool(HEADINGS.fullmatch(line.strip()))
        if parts and (new_heading or used_bytes + size > max_bytes):
            yield replace(base, section=heading, text="\n".join(parts))
            parts, used_bytes = [], 0
        if new_heading:
            heading = line.strip()
        if size <= max_bytes:
            parts.append(line)
            used_bytes += size
        else:
            # Slice by Unicode code point. The original representation is retained.
            width = max(1, max_bytes // 4)
            for offset in range(0, len(line), width):
                yield replace(base, section=heading, text=line[offset : offset + width])
    if parts:
        yield replace(base, section=heading, text="\n".join(parts))
    for index, table in enumerate(page.tables, 1):
        for row in table.get("rows", []):
            line = " | ".join(cell or "" for cell in row)
            if not line.strip(" |"):
                continue
            width = len(line) if len(line.encode()) <= max_bytes else max(1, max_bytes // 4)
            for offset in range(0, len(line), width):
                yield replace(
                    base,
                    table=index,
                    text=line[offset : offset + width],
                    warnings=(*base.warnings, *table.get("warnings", [])),
                )


def encode(blocks_: list[Evidence], metadata: dict[str, Any]) -> str:
    return json.dumps(
        {"tender": metadata, "sources": [asdict(block) for block in blocks_]},
        ensure_ascii=False,
        default=str,
        separators=(",", ":"),
    )


def bound(prompt: str) -> int:
    # UTF-8 byte count deliberately overestimates ordinary text tokens.
    return len(prompt.encode()) + REQUEST_OVERHEAD


def batches(
    pages: list[SourcePage], metadata: dict[str, Any], batch_limit: int
) -> tuple[list[list[Evidence]], set[str], set[str]]:
    result: list[list[Evidence]] = []
    current: list[Evidence] = []
    seen: set[tuple[UUID, int, int | None, str]] = set()
    omitted: set[str] = set()
    index = 0
    all_pages = {f"{page.version_id}:{page.page}" for page in pages}
    for page in pages:
        for item in blocks(page, max(100, (batch_limit - REQUEST_OVERHEAD) // 3)):
            key = (item.version_id, item.page, item.table, item.text)
            if key in seen:
                continue
            seen.add(key)
            index += 1
            item = replace(item, source=index)
            if bound(encode([item], metadata)) > batch_limit:
                omitted.add(item.page_key)
                continue
            if current and bound(encode([*current, item], metadata)) > batch_limit:
                result.append(current)
                current = []
            current.append(item)
    if current:
        result.append(current)
    included = {item.page_key for batch in result for item in batch}
    return result, all_pages, omitted | (all_pages - included)
