import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID, uuid5

from app.schemas.documents import ExtractedPage

TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
CLAUSE = re.compile(
    r"^(?:(?:clause|section|article|schedule|annexure)\s+[\w.()-]+|\d+(?:\.\d+)+[.)]?\s+)", re.I
)


@dataclass(frozen=True)
class Chunk:
    id: UUID
    ordinal: int
    section: str
    page_start: int
    page_end: int
    kind: str
    content: str
    normalized: str
    digest: str
    tokens: int


@dataclass(frozen=True)
class Block:
    section: str
    page: int
    kind: str
    text: str


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).replace("\x00", "").split())


def token_count(text: str) -> int:
    # Approximation including punctuation, subword length and multibyte scripts.
    return sum(max(1, (len(token.encode("utf-8")) + 3) // 4) for token in TOKEN.findall(text))


def blocks(pages: Iterable[ExtractedPage]) -> Iterable[Block]:
    section = ""
    for page in sorted(pages, key=lambda row: row.page_number):
        if page.method in {"ocr_required", "failed"}:
            section = ""
            continue
        paragraph: list[str] = []
        for line in [*page.original_text.splitlines(keepends=True), "\n"]:
            heading = normalize(line)
            clause = bool(CLAUSE.match(heading))
            titled = bool(
                heading
                and len(heading) <= 100
                and heading.isupper()
                and sum(letter.isalpha() for letter in heading) >= 4
            )
            if not heading or clause or titled:
                if paragraph:
                    yield Block(section, page.page_number, "text", "".join(paragraph).strip())
                    paragraph = []
                if not heading:
                    continue
                section = heading[:160]
            paragraph.append(line)
        for table in page.tables:
            for row in table.rows:
                if any(row):
                    yield Block(
                        section, page.page_number, "table", " | ".join(cell or "" for cell in row)
                    )


def split(block: Block, limit: int) -> Iterable[Block]:
    if token_count(normalize(block.text)) <= limit:
        yield block
        return
    # Oversized paragraphs or rows can exceed the hard budget. Prefer whitespace boundaries.
    cursor = 0
    remaining = block.text
    while remaining:
        low, high = 1, len(remaining)
        while low < high:
            middle = (low + high + 1) // 2
            if token_count(normalize(remaining[:middle])) <= limit:
                low = middle
            else:
                high = middle - 1
        edge = low
        if edge < len(remaining):
            boundary = remaining.rfind(" ", 0, edge)
            if boundary > edge // 2:
                edge = boundary
        body = remaining[:edge].strip()
        if body:
            yield Block(block.section, block.page, block.kind, body)
        cursor += edge
        remaining = block.text[cursor:]


def chunk_pages(
    version: UUID, pages: Iterable[ExtractedPage], target: int = 600, overlap: int = 100
) -> list[Chunk]:
    if target < 1 or not 0 <= overlap < target:
        raise ValueError("Invalid chunk window")
    output: list[Chunk] = []
    seen: set[tuple[str, str, str, int, int]] = set()
    window: list[tuple[Block, int]] = []
    total = 0

    def emit() -> None:
        if not window:
            return
        first, last = window[0][0], window[-1][0]
        content = "\n\n".join(block.text for block, _ in window).replace("\x00", "")
        normalized = normalize(content)
        digest = sha256(normalized.encode()).hexdigest()
        key = (digest, first.section, first.kind, first.page, last.page)
        if key not in seen:
            seen.add(key)
            identity = uuid5(version, repr(key))
            output.append(
                Chunk(
                    identity,
                    len(output),
                    first.section,
                    first.page,
                    last.page,
                    first.kind,
                    content,
                    normalized,
                    digest,
                    token_count(normalized),
                )
            )

    for atom in blocks(pages):
        for block in split(atom, target):
            size = token_count(normalize(block.text))
            if not size:
                continue
            if window and (
                (window[-1][0].kind, window[-1][0].section) != (block.kind, block.section)
                or block.page > window[-1][0].page + 1
            ):
                emit()
                window, total = [], 0
            if total + size > target:
                emit()
                while window and (total > overlap or total + size > target):
                    total -= window.pop(0)[1]
            window.append((block, size))
            total += size
    emit()
    return output
