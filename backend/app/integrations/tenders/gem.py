"""Read visible procurement rows from public NICSI GeM HTML snapshots."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit
from zoneinfo import ZoneInfo

SOURCE_KEY = "gem"
SOURCE_NAME = "GeM"
LISTING_URL = "https://nicsi.nic.in/nicsi/nicsi-gem-bids/"
SOURCE_HOME = "https://bidplus.gem.gov.in/all-bids"
ISSUER = "National Informatics Centre Services Inc. (NICSI)"
DEPARTMENT = "Ministry of Electronics and Information Technology"
MAX_SNAPSHOT_BYTES = 2_000_000
IST = ZoneInfo("Asia/Kolkata")
HEADERS = ("S. No.", "Bid Number", "Start Date", "End Date", "Brief Description", "Document")
BID_REFERENCE = re.compile(r"\bGEM/\d{4}/(?:B|R)/\d+\b")
CLOSING_DATE = re.compile(r"\d{2}-\d{2}-\d{4}\s+\d{1,2}:\d{2}\s+[AP]M", re.IGNORECASE)


class SnapshotFormatError(ValueError):
    """An unrecognized or invalid public snapshot."""


@dataclass(frozen=True, slots=True)
class GemNotice:
    reference_number: str
    title: str
    published_on: date | None
    closes_at: datetime | None
    official_url: str
    document_url: str | None


@dataclass
class Cell:
    fragments: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self.fragments).split())


class BidTable(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found = False
        self.rows: list[list[Cell]] = []
        self._matching = False
        self._in_table = False
        self._row: list[Cell] | None = None
        self._cell: Cell | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._in_table = True
            self._matching = False
        elif self._in_table and tag == "tr":
            self._row = []
        elif self._row is not None and tag in {"th", "td"}:
            self._cell = Cell()
            self._row.append(self._cell)
        elif self._cell is not None and tag == "a":
            href = dict(attrs).get("href")
            if href:
                self._cell.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"th", "td"}:
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if tuple(cell.text for cell in self._row) == HEADERS:
                self._matching = self.found = True
            elif self._matching and self._row:
                self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self._in_table = self._matching = False

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.fragments.append(data)


def official_link(links: list[str], hostname: str, path_prefix: str) -> str | None:
    for link in links:
        absolute = urljoin(LISTING_URL, link)
        url = urlsplit(absolute)
        if (
            url.scheme == "https"
            and url.netloc == hostname
            and url.path.startswith(path_prefix)
            and len(absolute) <= 2000
        ):
            return absolute
    return None


def parse_snapshot(html: str) -> list[GemNotice]:
    table = BidTable()
    table.feed(html)
    table.close()
    if not table.found:
        raise SnapshotFormatError("NICSI GeM bid table was not found")

    notices: dict[str, GemNotice] = {}
    for row in table.rows:
        if len(row) == 1 and row[0].text.startswith("No "):
            continue
        if len(row) != len(HEADERS):
            raise SnapshotFormatError("NICSI GeM bid table format changed")
        _, bid, start, end, brief, document = row
        reference = BID_REFERENCE.search(bid.text)
        url = official_link(bid.links, "bidplus.gem.gov.in", "/advance-search")
        if (
            reference is None
            or url is None
            or parse_qs(urlsplit(url).query).get("text") != [reference[0]]
            or not brief.text
            or len(brief.text) > 5000
        ):
            raise SnapshotFormatError("GeM row has an invalid reference, title, or link")

        try:
            published_on = datetime.strptime(start.text, "%d-%m-%Y").date() if start.text else None
            closing = CLOSING_DATE.search(end.text)
            if end.text and closing is None:
                raise ValueError("Invalid closing date")
            closes_at = (
                datetime.strptime(closing[0], "%d-%m-%Y %I:%M %p")
                .replace(tzinfo=IST)
                .astimezone(UTC)
                if closing
                else None
            )
        except ValueError as exc:
            raise SnapshotFormatError("GeM row has an invalid date") from exc

        notice = GemNotice(
            reference[0],
            brief.text,
            published_on,
            closes_at,
            url,
            official_link(document.links, "nicsi.nic.in", "/nicsi/pdfs/gem-bids/"),
        )
        if notice.reference_number in notices and notices[notice.reference_number] != notice:
            raise SnapshotFormatError("Snapshot has conflicting rows for one GeM reference")
        notices[notice.reference_number] = notice

    return list(notices.values())
