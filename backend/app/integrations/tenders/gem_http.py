"""Shared GeM browser request contract for mocks and explicitly authorized use."""

import asyncio
import errno
import json
import re
import socket
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from http.cookies import SimpleCookie
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

ORIGIN = "https://bidplus.gem.gov.in"
COOKIE = "csrf_gem_cookie"
FORM_FIELD = "csrf_bd_gem_nk"


class GemListingFilters(BaseModel):
    """Only values verified in recorded requests are accepted."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bid_status: Literal["ongoing_bids"] = "ongoing_bids"
    bid_type: Literal["all"] = "all"
    sort: Literal["Bid-Start-Date-Latest"] = "Bid-Start-Date-Latest"

    def payload(self) -> dict[str, object]:
        return {
            "param": {"searchBid": "", "searchType": "fullText"},
            "filter": {
                "bidStatusType": self.bid_status,
                "byType": self.bid_type,
                "highBidValue": "",
                "byEndDate": {"from": "", "to": ""},
                "sort": self.sort,
            },
        }

    def checkpoint_key(self) -> str:
        return json.dumps(
            {"url": f"{ORIGIN}/all-bids-data", **self.payload()},
            sort_keys=True,
            separators=(",", ":"),
        )


DEFAULT_FILTERS = GemListingFilters()
LISTING_QUERY = DEFAULT_FILTERS.checkpoint_key()
HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Origin": ORIGIN,
    "Referer": f"{ORIGIN}/all-bids",
    "X-Requested-With": "XMLHttpRequest",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
}
HTML_TITLE = re.compile(r"<title\b[^>]*>([^<]{0,180})</title\s*>", re.IGNORECASE)
SAFE_TITLES = {
    "access denied",
    "bad request",
    "error",
    "forbidden",
    "internal server error",
    "just a moment",
    "login",
    "request blocked",
    "service unavailable",
    "sign in",
    "too many requests",
}
SESSION_ERRORS = {
    "csrf token mismatch",
    "csrf token is invalid",
    "invalid csrf token",
    "csrf validation failed",
    "session expired",
    "your session has expired",
}


def transport_error_code(error: BaseException) -> str:
    """Classify network failures without exposing request data or exception text."""
    if isinstance(error, httpx.ConnectTimeout):
        return "connect_timeout"
    if isinstance(error, httpx.ReadTimeout):
        return "read_timeout"
    if isinstance(error, httpx.WriteTimeout):
        return "write_timeout"
    if isinstance(error, httpx.PoolTimeout):
        return "pool_timeout"
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return "timeout"
    cause: BaseException | None = error
    # HTTPX and httpcore wrap the underlying socket/SSL exception.
    for _ in range(8):
        if cause is None:
            break
        if isinstance(cause, ssl.SSLCertVerificationError):
            return "tls_certificate_error"
        if isinstance(cause, ssl.SSLError):
            return "tls_error"
        if isinstance(cause, socket.gaierror):
            return "dns_error"
        cause = cause.__cause__ or cause.__context__
    return "network"


def transport_detail(error: httpx.RequestError) -> str:
    """Return only fixed operation and cause labels, never request data or exception text."""
    try:
        path = error.request.url.path
    except RuntimeError:  # No request attached to this transport exception.
        path = ""
    operation = {
        "/all-bids": "session GET",
        "/all-bids/": "session GET",
        "/all-bids-data": "listing POST",
    }.get(path, "GeM request")
    cause = transport_error_code(error)
    if cause == "network":
        for kind, label in (
            (httpx.ConnectError, "connection failed"),
            (httpx.ReadError, "read failed"),
            (httpx.WriteError, "write failed"),
            (httpx.RemoteProtocolError, "remote protocol error"),
            (httpx.ProxyError, "proxy error"),
        ):
            if isinstance(error, kind):
                cause = label
                break
        nested: BaseException | None = error
        for _ in range(8):
            if nested is None:
                break
            if isinstance(nested, OSError) and nested.errno is not None:
                reason = {
                    errno.ECONNREFUSED: "connection refused",
                    errno.ECONNRESET: "connection reset",
                    errno.EHOSTUNREACH: "host unreachable",
                    errno.ENETUNREACH: "network unreachable",
                    errno.ETIMEDOUT: "socket timeout",
                    errno.EPIPE: "broken pipe",
                    errno.ECONNABORTED: "connection aborted",
                }.get(nested.errno)
                if reason:
                    cause = reason
                    break
            nested = nested.__cause__ or nested.__context__
    return f"{operation} · {cause.replace('_', ' ')}"


class ProbeError(Exception):
    """A sanitized failure with machine-readable information."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_response",
        status: int | None = None,
        transport: str | None = None,
        retry_after: int | datetime | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.transport = transport
        self.retry_after = retry_after


class SessionExpired(ProbeError):
    pass


class CsrfMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.token: str | None = None
        self.script_type: str | None = None

    def _accept(self, value: object) -> None:
        token = clean_token(value) if isinstance(value, str) else None
        if token:
            if self.token and self.token != token:
                raise ProbeError("Conflicting CSRF fields on session page.", code="ambiguous_csrf")
            self.token = token

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        name = (fields.get("name") or fields.get("id") or "").casefold()
        kind = (fields.get("type") or "").casefold()
        if tag == "meta" and name in {"csrf-token", "csrf_token", FORM_FIELD}:
            self._accept(fields.get("content"))
        elif tag == "input" and name == FORM_FIELD and kind == "hidden":
            self._accept(fields.get("value"))
        elif tag == "script" and "src" not in fields:
            self.script_type = kind

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.script_type = None

    def handle_data(self, data: str) -> None:
        # Only accept an explicit GeM field in a JSON object or literal declaration.
        # Never execute scripts or infer tokens from arbitrary page text.
        if self.script_type == "application/json":
            try:
                config = json.loads(data)
            except (ValueError, RecursionError):
                return
            if isinstance(config, dict):
                self._accept(config.get(FORM_FIELD))
        elif self.script_type in {"", "text/javascript", "application/javascript"}:
            match = re.fullmatch(
                rf"""\s*(?:var|let|const)\s+{FORM_FIELD}\s*=\s*(['"])([\w+/=.-]+)\1\s*;?\s*""",
                data,
                re.ASCII,
            )
            if match:
                self._accept(match[2])


def clean_token(value: str | None) -> str | None:
    return value if value and not any(char.isspace() for char in value) else None


def mime_type(response: httpx.Response) -> str:
    return str(response.headers.get("content-type", "")).partition(";")[0].strip().lower()


def safe_content_type(response: httpx.Response) -> str:
    mime = mime_type(response)
    if mime not in {
        "text/html",
        "text/plain",
        "application/json",
        "application/octet-stream",
        "application/pdf",
    }:
        mime = (
            "application/*+json"
            if mime.startswith("application/") and mime.endswith("+json")
            else "[unknown]"
        )
    if re.search(
        r'(?:^|;)\s*charset\s*=\s*"?utf-8"?\s*(?:;|$)',
        response.headers.get("content-type", ""),
        re.IGNORECASE,
    ):
        mime += "; charset=utf-8"
    return mime


def note_response(label: str, response: httpx.Response, started: float) -> None:
    print(
        f"{label}: HTTP {response.status_code}, "
        f"{safe_content_type(response)}, {perf_counter() - started:.3f}s"
    )


def retry_deadline(value: int | datetime | None) -> datetime | None:
    if isinstance(value, int):
        return datetime.now(UTC) + timedelta(seconds=value)
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return None


def check_status(response: httpx.Response) -> None:
    code = response.status_code
    if response.is_success:
        return
    if code == 429 or 500 <= code < 600:
        retry_after: int | datetime | None = None
        retry = response.headers.get("retry-after", "")
        try:
            if re.fullmatch(r"[0-9]{1,10}", retry):
                retry_after = int(retry)
                guidance = f"retry no earlier than {retry_after} seconds"
            elif retry:
                retry_after = parsedate_to_datetime(retry)
                guidance = f"retry after {retry_after.isoformat()}"
            else:
                guidance = "no Retry-After supplied"
        except (ValueError, TypeError, OverflowError):
            guidance = "invalid Retry-After"
        raise ProbeError(
            f"HTTP {code}. Stopped. {guidance}.",
            code="rate_limited" if code == 429 else "unavailable",
            status=code,
            retry_after=retry_after,
        )
    if code in {401, 403} or response.is_redirect:
        raise ProbeError(
            f"HTTP {code}. Access restricted or redirected. Stopped.",
            code="access_restricted",
            status=code,
        )
    raise ProbeError(f"Unexpected HTTP {code}.", status=code)


def is_challenge(markup: str) -> bool:
    return bool(
        re.search(
            r"captcha required|verify (?:that )?you are human|"
            r"<title\b[^>]*>\s*(?:access denied|request blocked|just a moment|"
            r"sign in\b|log\s?in\b)",
            markup,
            re.IGNORECASE,
        )
    )


def note_json_response(
    label: str,
    response: httpx.Response,
    started: float,
    classification: str,
    *,
    decoded: bool,
    markup: str | None,
) -> None:
    url = response.url
    safe_url = "[redacted]"
    if url.scheme == "https" and url.netloc == httpx.URL(ORIGIN).netloc:
        path = (
            url.path if url.path in {"/all-bids", "/all-bids/", "/all-bids-data"} else "[redacted]"
        )
        if re.fullmatch(r"/public-bid-other-details/[0-9]+", url.path):
            path = "/public-bid-other-details/[id]"
        safe_url = f"{ORIGIN}/{path.lstrip('/')}"

    title = "-"
    if markup is not None:
        match = HTML_TITLE.search(markup[:8192])
        if match:
            candidate = " ".join(unescape(match[1]).casefold().split()).rstrip(".")
            title = candidate if candidate in SAFE_TITLES else "[redacted]"
        elif re.search(r"<title\b", markup[:8192], re.IGNORECASE):
            title = "[redacted]"
    details = (
        f"{label}: HTTP {response.status_code}, Content-Type={safe_content_type(response)}, "
        f"body_bytes={len(response.content)}, url={safe_url}, "
        f"json={'yes' if decoded else 'no'}, classification={classification}, "
        f"html_title={title}, {perf_counter() - started:.3f}s"
    )
    if not decoded:
        # Only fixed structural markers are included. Server text and attributes can hold secrets.
        if markup is not None:
            prefix = re.match(r"<(html|head|title|body|h1|p|div)\b", markup, re.IGNORECASE)
            marker = f"<{prefix[1].lower()}>" if prefix else "<markup>"
        else:
            leading = response.content.lstrip()[:1]
            marker = {b"{": "{", b"[": "[", b"": "(empty)"}.get(leading, "(non-JSON text)")
        details += f", preview={marker}[redacted]"
    print(details)


def read_object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ProbeError(f"Expected an object for {label}.")
    return value


def confirmed_expiration(response: httpx.Response, body: object) -> bool:
    if response.status_code not in {200, 400, 401, 403, 419, 422}:
        return False
    if isinstance(body, dict):
        message = body.get("message")
    elif mime_type(response) in {"text/plain", "text/html"}:
        match = re.search(r"<(?:title|h1)>\s*([^<]+)\s*</(?:title|h1)>", response.text, re.I)
        message = match[1] if match else response.text.strip()
    else:
        return False
    return isinstance(message, str) and message.strip().casefold().rstrip(".") in SESSION_ERRORS


def check_application_status(body: Mapping[str, object]) -> None:
    if (
        "status" in body and (body["status"] not in (1, "1") or isinstance(body["status"], bool))
    ) or ("code" in body and body["code"] not in (200, "200")):
        raise ProbeError("GeM reported an application-level failure.")


@dataclass(frozen=True)
class _CsrfCookie:
    value: str = field(repr=False)
    expires_at: int | None = None
    scope: tuple[str, str] | None = None


@dataclass(frozen=True)
class CsrfObservation:
    request_token_changed: bool | None
    response_token_changed: bool | None
    expiration_refreshed: bool | None
    cookie_reissued: bool | None


@dataclass
class RequestMetrics:
    requests: int = 0
    failures: int = 0
    seconds: float = 0


class GemSession:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        diagnostics: bool = True,
        request_delay: float = 0,
        metrics: RequestMetrics | None = None,
    ) -> None:
        self.client = client
        self.diagnostics = diagnostics
        self.request_delay = request_delay
        self.metrics = metrics if metrics is not None else RequestMetrics()
        self._last_response_at: float | None = None
        self.markup_token: str | None = None
        self.refreshed = False
        self._cookie_previously_available = False
        self._previous_request_cookie: _CsrfCookie | None = None
        self.csrf_observation: CsrfObservation | None = None

    async def _pace(self) -> None:
        if self._last_response_at is not None and self.request_delay > 0:
            await asyncio.sleep(
                max(0, self._last_response_at + self.request_delay - perf_counter())
            )

    async def _send(
        self,
        method: str,
        url: str | httpx.URL,
        *,
        form: Mapping[str, str] | None = None,
    ) -> tuple[httpx.Response, float]:
        started = perf_counter()
        self.metrics.requests += 1
        try:
            response = await self.client.request(
                method,
                url,
                headers=HEADERS if form is not None else None,
                data=form,
                follow_redirects=False,
            )
            if not response.is_success and not response.is_redirect:
                self.metrics.failures += 1
            return response, started
        except (httpx.RequestError, asyncio.CancelledError):
            self.metrics.failures += 1
            raise
        finally:
            self._last_response_at = perf_counter()
            self.metrics.seconds += self._last_response_at - started

    async def initialize(self) -> None:
        url = httpx.URL(f"{ORIGIN}/all-bids")
        received_names: set[str] = set()
        html = None
        for _redirect_count in range(4):
            await self._pace()
            response, started = await self._send("GET", url)
            if self.diagnostics:
                note_response("Session GET", response, started)
            received_names.update(response.cookies.keys())
            if response.status_code == 429:
                check_status(response)
            if mime_type(response) == "text/html" and is_challenge(response.text):
                self.metrics.failures += int(response.is_success or response.is_redirect)
                raise ProbeError(
                    "Interactive challenge or access restriction. Stopped.",
                    code="access_restricted",
                )
            if not response.is_redirect:
                check_status(response)
                if mime_type(response) != "text/html":
                    self.metrics.failures += 1
                    raise ProbeError("Expected an HTML session page.")
                html = response
                break
            destination = response.next_request
            if (
                destination is None
                or destination.url.scheme != "https"
                or destination.url.netloc != httpx.URL(ORIGIN).netloc
                or destination.url.userinfo
                or destination.url.path not in {"/all-bids", "/all-bids/"}
            ):
                self.metrics.failures += 1
                raise ProbeError(
                    "Session redirect leaves the allowed public flow. Stopped.",
                    code="access_restricted",
                )
            url = destination.url
        if html is None:
            self.metrics.failures += 1
            raise ProbeError("Too many session redirects. Stopped.", code="access_restricted")
        if self.diagnostics:
            print(f"Session redirects: {_redirect_count}. Cookies received: {len(received_names)}")
        self.markup_token = None
        if not self.listing_cookie_available():
            markup = CsrfMarkup()
            markup.feed(html.text)
            markup.close()
            self.markup_token = markup.token
            if not self.markup_token:
                self.metrics.failures += 1
                raise ProbeError(
                    "No CSRF cookie or recognized CSRF field was returned.", code="missing_csrf"
                )
            if self.diagnostics:
                print("CSRF source: recognized session markup")
        else:
            self._cookie_previously_available = True
            if self.diagnostics:
                print("CSRF source: session cookie")

    def listing_cookie_available(self) -> bool:
        return self._csrf_cookie("/all-bids-data") is not None

    def _csrf_cookie(self, path: str) -> _CsrfCookie | None:
        # Use HTTPX's outgoing header so only cookies matching this URL can supply the form token.
        request = self.client.build_request("POST", path)
        header = request.headers.get("cookie", "")
        # SimpleCookie can discard an entire header for one unrelated non-standard
        # cookie. Parse only the matching pair, still scoped by HTTPX to the POST URL.
        pairs = [
            part.strip() for part in header.split(";") if part.strip().startswith(f"{COOKIE}=")
        ]
        if len(pairs) > 1:
            raise ProbeError("Multiple CSRF cookies match this endpoint.", code="ambiguous_csrf")
        if not pairs:
            return None
        morsel = SimpleCookie(pairs[0]).get(COOKIE)
        value = clean_token(morsel.value) if morsel else None
        if value is None:
            return None

        # Expiry is diagnostic only. Report it as unknown if the jar has no unique match.
        matches = [
            cookie
            for cookie in self.client.cookies.jar
            if cookie.name == COOKIE and cookie.value == value
        ]
        if len(matches) != 1:
            return _CsrfCookie(value)
        match = matches[0]
        return _CsrfCookie(value, match.expires, (match.domain, match.path))

    def _observe_csrf(
        self, before: _CsrfCookie | None, after: _CsrfCookie | None, response: httpx.Response
    ) -> None:
        previous = self._previous_request_cookie
        reissued = (
            any(
                cookie.name == COOKIE
                and cookie.value == after.value
                and (cookie.domain, cookie.path) == after.scope
                for cookie in response.cookies.jar
            )
            if after and after.scope is not None
            else None
        )
        expiration_refreshed = None
        if before and after and before.expires_at is not None and after.expires_at is not None:
            # Max-Age is resolved in whole seconds. Renewal can leave the same deadline.
            expiration_refreshed = after.expires_at > before.expires_at or (
                reissued is True and after.expires_at == before.expires_at
            )
        self.csrf_observation = CsrfObservation(
            request_token_changed=before.value != previous.value if before and previous else None,
            response_token_changed=before.value != after.value if before and after else None,
            expiration_refreshed=expiration_refreshed,
            cookie_reissued=reissued,
        )
        self._previous_request_cookie = before

    async def post_json[T](
        self,
        label: str,
        path: str,
        form: Mapping[str, str],
        validate: Callable[[object], T],
    ) -> T:
        try:
            return await self._post_json(label, path, form, validate)
        except SessionExpired:
            if self.refreshed:
                raise
            self.refreshed = True
            self.client.cookies.clear()
            if self.diagnostics:
                print("Session or CSRF cookie expired or was cleared. Reinitializing once.")
            await self.initialize()
            return await self._post_json(label, path, form, validate)

    async def _post_json[T](
        self,
        label: str,
        path: str,
        form: Mapping[str, str],
        validate: Callable[[object], T],
    ) -> T:
        await self._pace()
        cookie = self._csrf_cookie(path)
        if cookie:
            self._cookie_previously_available = True
            self.markup_token = None
        token = cookie.value if cookie else self.markup_token
        if not token:
            if self._cookie_previously_available:
                raise SessionExpired("The GeM CSRF cookie expired or was cleared.")
            raise ProbeError("No current CSRF token for the requested endpoint.")
        response, started = await self._send("POST", path, form={**form, FORM_FIELD: token})
        try:
            body = response.json()
            decoded = True
        except (ValueError, RecursionError):
            body = None
            decoded = False
        text = response.text.lstrip("\ufeff \t\r\n") if not decoded else ""
        markup = text if text.startswith("<") else None

        def report(classification: str) -> None:
            if classification != "valid_json" and (response.is_success or response.is_redirect):
                self.metrics.failures += 1
            if self.diagnostics:
                note_json_response(
                    label, response, started, classification, decoded=decoded, markup=markup
                )

        if response.status_code == 429:
            report("rate_limited")
            check_status(response)
        if markup is not None and is_challenge(markup):
            report("security_challenge")
            raise ProbeError(
                "Interactive challenge or access restriction. Stopped.", code="access_restricted"
            )
        if confirmed_expiration(response, body):
            report("session_expired")
            raise SessionExpired("GeM explicitly rejected the CSRF token or session.")
        if not response.is_success:
            report("http_error")
            check_status(response)
        if not decoded:
            if markup is not None:
                report("html")
                raise ProbeError("GeM returned HTML where JSON was expected. Stopped.")
            report("malformed_json")
            raise ProbeError("Invalid JSON from GeM.")
        try:
            result = validate(body)
        except ProbeError:
            report("unexpected_json")
            raise
        report("valid_json")
        self._observe_csrf(cookie, self._csrf_cookie(path), response)
        return result


def require_external_id(value: str) -> None:
    if not re.fullmatch(r"[0-9]{1,180}", value):
        raise ProbeError("GeM external ID must contain ASCII digits.", code="invalid_id")


async def read_listing[T](
    session: GemSession,
    page_number: int,
    validate: Callable[[object], T],
    filters: GemListingFilters = DEFAULT_FILTERS,
) -> T:
    if page_number < 1:
        raise ProbeError("Page numbers start at one.", code="invalid_page")
    payload = filters.payload()
    if page_number > 1:
        payload["page"] = page_number
    return await session.post_json(
        f"Listing page {page_number}", "/all-bids-data", {"payload": json.dumps(payload)}, validate
    )


def document_path(external_id: str, tender_type: Literal["bid", "reverse_auction"] = "bid") -> str:
    """Bid notices use showbidDocument; reverse auctions use showradocumentPdf."""
    require_external_id(external_id)
    if tender_type == "reverse_auction":
        return f"/showradocumentPdf/{external_id}"
    return f"/showbidDocument/{external_id}"


def document_url(external_id: str, tender_type: Literal["bid", "reverse_auction"] = "bid") -> str:
    return f"{ORIGIN}{document_path(external_id, tender_type)}"


async def read_pdf(
    client: httpx.AsyncClient,
    external_id: str,
    *,
    limit: int,
    diagnostics: bool = False,
    tender_type: Literal["bid", "reverse_auction"] = "bid",
) -> bytes:
    path = document_path(external_id, tender_type)
    started = perf_counter()
    async with client.stream(
        "GET",
        path,
        headers={"Accept": "application/pdf"},
        follow_redirects=False,
    ) as response:
        if diagnostics:
            note_response("Cookie-free PDF GET", response, started)
        check_status(response)
        if response.status_code != 200 or mime_type(response) != "application/pdf":
            raise ProbeError("Expected a complete application/pdf response from the document URL.")
        data = bytearray()
        async for chunk in response.aiter_bytes():
            if len(data) + len(chunk) > limit:
                raise ProbeError("Document exceeded the sample limit.")
            data.extend(chunk)
    if not data:
        raise ProbeError("Document response was empty.", code="empty_document")
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ProbeError("Document lacks a PDF header or end marker.")
    return bytes(data)


async def read_flags(session: GemSession, external_id: str) -> tuple[bool, bool]:
    require_external_id(external_id)
    return await session.post_json(
        "Corrigendum flags", f"/public-bid-other-details/{external_id}", {}, parse_flags
    )


def parse_flags(value: object) -> tuple[bool, bool]:
    body = read_object(value, "corrigendum")
    check_application_status(body)
    flags = read_object(body.get("response"), "corrigendum response")
    if (
        body.get("status") != 1
        or body.get("code") != 200
        or not all(
            isinstance(flags.get(field), bool) for field in ("corrigendum", "representation")
        )
    ):
        raise ProbeError("Unexpected corrigendum flag response.")
    return flags["corrigendum"] is True, flags["representation"] is True
