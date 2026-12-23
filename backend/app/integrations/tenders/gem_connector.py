"""GeM listing contract and normalization for permitted captures and mock transports."""

import re
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx
from pydantic import JsonValue

from app.core.config import Settings
from app.integrations.tenders.gem import SOURCE_HOME, SOURCE_KEY, SOURCE_NAME
from app.integrations.tenders.gem_http import (
    DEFAULT_FILTERS,
    ORIGIN,
    GemListingFilters,
    GemSession,
    ProbeError,
    RequestMetrics,
    check_application_status,
    document_url,
    read_flags,
    read_listing,
    read_object,
    read_pdf,
    transport_detail,
    transport_error_code,
)
from app.integrations.tenders.source import (
    CorrigendumFlags,
    NormalizedTender,
    SourceCapabilities,
    SourceInfo,
    SourcePage,
    TenderStatus,
    TenderType,
)

GEM = SourceInfo(SOURCE_KEY, SOURCE_NAME, SOURCE_HOME)
PAGE_SIZE = 10
REFERENCE = re.compile(r"GEM/[0-9]{4}/([BR])/[0-9]+")


def parse_listing(body: object, page_number: int | None = None) -> SourcePage:
    envelope = read_object(body, "GeM listing")
    check_application_status(envelope)
    outer = read_object(envelope.get("response"), "response")
    check_application_status(outer)
    result = read_object(outer.get("response"), "response.response")
    check_application_status(result)
    total, offset, exact, rows = (
        result.get(k) for k in ("numFound", "start", "numFoundExact", "docs")
    )
    if (
        type(total) is not int
        or total < 0
        or type(offset) is not int
        or offset < 0
        or (exact is not None and not isinstance(exact, bool))
        or not isinstance(rows, list)
    ):
        raise ProbeError("Unexpected GeM listing metadata or docs.")
    if page_number is not None and (
        offset != (page_number - 1) * PAGE_SIZE or len(rows) > PAGE_SIZE
    ):
        raise ProbeError("Unexpected GeM pagination offset or page length.", code="invalid_page")
    more = bool(rows) and (offset + len(rows) < total if exact is True else len(rows) >= PAGE_SIZE)
    return SourcePage(rows, offset, total, exact, offset // PAGE_SIZE + 2 if more else None)


def text_value(value: object, *, limit: int, multiple: bool = False) -> str | None:
    if isinstance(value, list):
        if multiple:
            value = ", ".join(
                dict.fromkeys(
                    item.strip() for item in value if isinstance(item, str) and item.strip()
                )
            )
        else:
            value = value[0] if len(value) == 1 else None
    if type(value) is int:
        value = str(value)
    if isinstance(value, str) and 0 < len(value.strip()) <= limit and "\x00" not in value:
        return value.strip()
    return None


def amount(value: object, places: int) -> Decimal | None:
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if not isinstance(value, (str, int, float)) or isinstance(value, bool) or len(str(value)) > 64:
        return None
    try:
        number = Decimal(str(value))
        if number.is_finite() and 0 <= number < 10 ** (18 - places):
            rounded = number.quantize(Decimal(1).scaleb(-places))
            return rounded if rounded == number else None
    except InvalidOperation:
        pass
    return None


START_FIELDS = ("final_start_date_sort", "final_start_date", "b_start_date")
END_FIELDS = ("final_end_date_sort", "final_end_date", "b_end_date")


@dataclass(frozen=True)
class GeMDate:
    field: str | None = None
    day: date | None = None
    instant: datetime | None = None
    issue: str | None = None


def source_date(row: Mapping[str, object], fields: tuple[str, ...]) -> GeMDate:
    unreadable = None
    for field in fields:
        value = row.get(field)
        if field_missing(value):
            continue
        raw = text_value(value, limit=100)
        if raw is not None:
            try:
                parsed = datetime.fromisoformat(raw)
                if parsed.utcoffset() is None:
                    return GeMDate(field, parsed.date(), issue="missing_timezone")
                return GeMDate(field, parsed.date(), parsed.astimezone(UTC))
            except (ValueError, OverflowError):
                pass
        unreadable = unreadable or field
    return GeMDate(unreadable, issue="unreadable" if unreadable else "missing")


def metadata(value: JsonValue, depth: int = 0) -> JsonValue:
    if depth >= 24:
        raise ProbeError("GeM metadata nesting exceeds the limit.")
    if isinstance(value, dict):
        return {
            key: metadata(item, depth + 1)
            for key, item in value.items()
            if not re.search(r"[\x00\ud800-\udfff]", key)
            and not re.search(
                r"token|csrf|cookie|password|credential|authorization|session|secret|api[_-]?key",
                key,
                re.IGNORECASE,
            )
        }
    if isinstance(value, list):
        return [metadata(item, depth + 1) for item in value]
    if isinstance(value, str) and re.search(r"[\x00\ud800-\udfff]", value):
        raise ProbeError("GeM metadata contains an invalid character.")
    return value


def field_missing(value: object) -> bool:
    if isinstance(value, list):
        return not value or all(field_missing(item) for item in value)
    return value is None or (
        isinstance(value, str)
        and value.strip().casefold() in {"", "na", "n/a", "none", "null", "-"}
    )


def gem_id(value: object) -> str | None:
    candidate = text_value(value, limit=180)
    return candidate if candidate and re.fullmatch(r"[0-9]{1,180}", candidate) else None


def first_name(row: Mapping[str, object], *fields: str, limit: int) -> str | None:
    for field in fields:
        value = row.get(field)
        if isinstance(value, list):
            value = [item for item in value if not field_missing(item)]
        if isinstance(value, (list, str)) and not field_missing(value):
            candidate = text_value(value, limit=limit, multiple=True)
            if candidate is not None:
                return candidate
    return None


def gem_parent_reference(row: Mapping[str, object], reference: str, external_id: str) -> str | None:
    parent_id = gem_id(row.get("b_id_parent"))
    if parent_id == external_id:
        return None
    for field in ("b_bid_number_parent", "parent_bid_number"):
        parent = text_value(row.get(field), limit=180)
        if parent and REFERENCE.fullmatch(parent) and parent != reference:
            return parent
    return None


def source_flag(value: object) -> bool | None:
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if isinstance(value, bool):
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    return None


def normalize_gem(record: object) -> NormalizedTender:
    row = read_object(record, "GeM tender")
    primary_id = gem_id(row.get("b_id"))
    listing_id = gem_id(row.get("id"))
    external_id = listing_id if field_missing(row.get("b_id")) else primary_id
    if primary_id is not None and listing_id is not None and primary_id != listing_id:
        raise ProbeError("Conflicting GeM listing and tender identifiers.", code="invalid_record")
    reference = text_value(row.get("b_bid_number"), limit=180)
    match = REFERENCE.fullmatch(reference or "")
    if external_id is None or reference is None or match is None:
        raise ProbeError(
            "GeM record is missing a valid ID or bid reference.", code="invalid_record"
        )
    tender_type: TenderType = "bid" if match[1] == "B" else "reverse_auction"
    parent = gem_parent_reference(row, reference, external_id)
    parent_id = gem_id(row.get("b_id_parent"))
    ref_supplied = any(
        not field_missing(row.get(key)) for key in ("b_bid_number_parent", "parent_bid_number")
    )
    if (
        tender_type != "reverse_auction"
        or parent_id == external_id
        or (ref_supplied and not parent)
    ):
        parent_id = None
    start = source_date(row, START_FIELDS)
    end = source_date(row, END_FIELDS)
    status: TenderStatus = "unknown"
    status_value = text_value(row.get("tender_status"), limit=12)
    if status_value == "open":
        status = "open"
    elif status_value == "closed":
        status = "closed"
    elif status_value == "cancelled":
        status = "cancelled"
    category = first_name(row, "b_category_name", "bd_category_name", limit=180)
    original = metadata(row)  # type: ignore[arg-type]
    assert isinstance(original, dict)
    return NormalizedTender(
        source=GEM.code,
        external_id=external_id,
        reference_number=reference,
        title=text_value(row.get("b_title"), limit=5000) or category,
        description=text_value(row.get("b_description"), limit=5000),
        ministry=first_name(row, "ba_official_details_minName", "b_ministry_name", limit=240),
        department=first_name(row, "ba_official_details_deptName", "b_department_name", limit=240),
        organization=text_value(row.get("b_organization_name"), limit=240, multiple=True),
        category=category,
        quantity=amount(row.get("b_total_quantity"), 3),
        tender_type=tender_type,
        published_on=start.day,
        starts_at=start.instant,
        closes_at=end.instant,
        estimated_value=amount(row.get("estimated_value"), 2),
        emd=amount(row.get("emd"), 2),
        status=status,
        parent_reference=parent,
        parent_provider_id=parent_id,
        is_boq=source_flag(row.get("bd_details_is_boq")),
        is_custom=source_flag(row.get("b_is_custom_item")),
        is_global=source_flag(row.get("ba_is_global_tendering")),
        is_high_value=source_flag(row.get("is_high_value")),
        document_url=document_url(external_id, tender_type),
        corrigendum=row["corrigendum"] if isinstance(row.get("corrigendum"), bool) else None,
        representation=row["representation"]
        if isinstance(row.get("representation"), bool)
        else None,
        raw_metadata=original,
    )


async def request[T](operation: Awaitable[T]) -> T:
    try:
        return await operation
    except httpx.RequestError as exc:
        raise ProbeError(
            "GeM transport failed.", code=transport_error_code(exc), transport=transport_detail(exc)
        ) from None


class GemConnector:
    info = GEM
    capabilities = SourceCapabilities(documents=True, corrigenda=True)

    def __init__(
        self,
        *,
        authorized: bool = False,
        settings: Settings | None = None,
        transport: httpx.MockTransport | None = None,
        timeout: float = 15,
        connect_timeout: float | None = None,
        request_delay: float = 0,
        filters: GemListingFilters = DEFAULT_FILTERS,
    ) -> None:
        self.authorized = authorized
        self.settings = settings
        self.filters = filters
        self.request_delay = request_delay
        self.request_metrics = RequestMetrics()
        self.transport = transport
        self.reserve_request: Callable[[], Awaitable[None]] | None = None
        if connect_timeout is None:
            connect_timeout = settings.gem_connect_timeout_seconds if settings else 15
        self.timeout = httpx.Timeout(timeout, connect=connect_timeout)
        self.stack = AsyncExitStack()
        self.session: GemSession | None = None
        self.documents: httpx.AsyncClient | None = None

    def require_access(self) -> None:
        if isinstance(self.transport, httpx.MockTransport):
            return
        if not (self.authorized and self.settings and self.settings.gem_remote_enabled):
            raise ProbeError("Live GeM access is disabled.", code="access_disabled")
        if self.reserve_request is None or not self.settings.gem_budget_ready:
            raise ProbeError("GeM source limits are not configured.", code="source_limits_required")

    async def authorize_request(self, _request: httpx.Request) -> None:
        self.require_access()
        if self.reserve_request is not None:
            await self.reserve_request()

    async def __aenter__(self) -> "GemConnector":
        self.require_access()
        if self.session is not None:
            raise RuntimeError("GeM connector is already initialized.")
        try:
            client = await self.stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=ORIGIN,
                    transport=self.transport,
                    timeout=self.timeout,
                    trust_env=False,
                    event_hooks={"request": [self.authorize_request]},
                )
            )
            # Use a separate cookie jar for document requests.
            self.documents = await self.stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=ORIGIN,
                    transport=self.transport,
                    timeout=self.timeout,
                    trust_env=False,
                    event_hooks={"request": [self.authorize_request]},
                )
            )
            self.session = GemSession(
                client,
                diagnostics=False,
                request_delay=self.request_delay,
                metrics=self.request_metrics,
            )
            await request(self._open_session(self.session))
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def _open_session(self, session: GemSession) -> None:
        try:
            await session.initialize()
        except httpx.ConnectError as exc:
            # Only the initial connection, before any HTTP response. The request
            # hook must reserve and pace the second GET against the same budget.
            if (
                self.request_metrics.requests != 1
                or self.reserve_request is None
                or transport_error_code(exc) != "network"
            ):
                raise
            await session.initialize()

    async def __aexit__(self, *exc: object) -> None:
        self.session = None
        self.documents = None
        await self.stack.aclose()

    def initialized_session(self) -> GemSession:
        if self.session is None:
            raise RuntimeError("Initialize the GeM connector before requesting a page.")
        return self.session

    async def fetch_page(self, page_number: int) -> SourcePage:
        return await request(
            read_listing(
                self.initialized_session(),
                page_number,
                lambda body: parse_listing(body, page_number),
                self.filters,
            )
        )

    async def fetch_detail(self, external_id: str) -> NormalizedTender:
        raise NotImplementedError("The observed GeM contract does not provide full tender detail.")

    async def fetch_document(self, external_id: str, *, tender_type: TenderType = "bid") -> bytes:
        if self.documents is None:
            raise RuntimeError("Initialize the GeM connector before requesting a document.")
        self.documents.cookies.clear()
        return await request(
            read_pdf(self.documents, external_id, limit=10 * 1024 * 1024, tender_type=tender_type)
        )

    async def check_corrigenda(self, external_id: str) -> CorrigendumFlags:
        values = await request(read_flags(self.initialized_session(), external_id))
        return CorrigendumFlags(*values)

    def normalize(self, record: object) -> NormalizedTender:
        return normalize_gem(record)
