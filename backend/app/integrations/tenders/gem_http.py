"""Shared GeM browser request contract for mocks and explicitly authorized use."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.cookies import SimpleCookie
from time import perf_counter

import httpx

ORIGIN = "https://bidplus.gem.gov.in"
COOKIE = "csrf_gem_cookie"
FORM_FIELD = "csrf_bd_gem_nk"
HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Origin": ORIGIN,
    "Referer": f"{ORIGIN}/all-bids",
    "X-Requested-With": "XMLHttpRequest",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
}
SESSION_ERRORS = {
    "csrf token mismatch",
    "csrf token is invalid",
    "invalid csrf token",
    "csrf validation failed",
    "session expired",
    "your session has expired",
}


class ProbeError(Exception):
    """A sanitized failure with machine-readable information."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_response",
        status: int | None = None,
        retry_after: int | datetime | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.retry_after = retry_after


class SessionExpired(ProbeError):
    pass


class CsrfMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.token: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        name = fields.get("name")
        if tag == "meta" and name in {"csrf-token", FORM_FIELD}:
            self.token = clean_token(fields.get("content")) or self.token
        if tag == "input" and name == FORM_FIELD and fields.get("type") == "hidden":
            self.token = clean_token(fields.get("value")) or self.token


def clean_token(value: str | None) -> str | None:
    return value if value and not any(char.isspace() for char in value) else None


def mime_type(response: httpx.Response) -> str:
    return str(response.headers.get("content-type", "")).partition(";")[0].strip().lower()


def note_response(label: str, response: httpx.Response, started: float) -> None:
    mime = mime_type(response)
    safe_mime = mime if re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", mime) else "unknown"
    print(f"{label}: HTTP {response.status_code}, {safe_mime}, {perf_counter() - started:.3f}s")


def check_status(response: httpx.Response) -> None:
    code = response.status_code
    if response.is_success:
        return
    if code == 429 or code in {500, 502, 503, 504}:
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


def reject_challenge(response: httpx.Response) -> None:
    if mime_type(response) == "text/html":
        if re.search(
            r"captcha required|verify (?:that )?you are human|"
            r"<title>\s*(?:access denied|request blocked|just a moment)",
            response.text,
            re.IGNORECASE,
        ):
            raise ProbeError("Interactive challenge or access restriction. Stopped.")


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


class GemSession:
    def __init__(self, client: httpx.AsyncClient, *, diagnostics: bool = True) -> None:
        self.client = client
        self.diagnostics = diagnostics
        self.markup_token: str | None = None
        self.refreshed = False
        self._cookie_previously_available = False
        self._previous_request_cookie: _CsrfCookie | None = None
        self.csrf_observation: CsrfObservation | None = None

    async def initialize(self) -> None:
        url = httpx.URL(f"{ORIGIN}/all-bids")
        received_names: set[str] = set()
        html = None
        for _redirect_count in range(4):
            started = perf_counter()
            response = await self.client.get(url, follow_redirects=False)
            if self.diagnostics:
                note_response("Session GET", response, started)
            received_names.update(response.cookies.keys())
            if response.status_code == 429:
                check_status(response)
            reject_challenge(response)
            if not response.is_redirect:
                check_status(response)
                if mime_type(response) != "text/html":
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
                raise ProbeError("Session redirect leaves the allowed public flow. Stopped.")
            url = destination.url
        if html is None:
            raise ProbeError("Too many session redirects. Stopped.")
        if self.diagnostics:
            print(f"Session redirects: {_redirect_count}. Cookie names: {sorted(received_names)}")
        self.markup_token = None
        if not self.listing_cookie_available():
            markup = CsrfMarkup()
            markup.feed(html.text)
            self.markup_token = markup.token
            if not self.markup_token:
                raise ProbeError("No CSRF cookie or recognized CSRF field was returned.")
            if self.diagnostics:
                print("CSRF source: HTML metadata or hidden field")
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
        if len(re.findall(rf"(?:^|;\s*){COOKIE}=", header)) > 1:
            raise ProbeError("Multiple CSRF cookies match this endpoint.", code="ambiguous_csrf")
        morsel = SimpleCookie(header).get(COOKIE)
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

    async def post_json(self, label: str, path: str, form: Mapping[str, str]) -> dict[str, object]:
        try:
            return await self._post_json(label, path, form)
        except SessionExpired:
            if self.refreshed:
                raise
            self.refreshed = True
            self.client.cookies.clear()
            if self.diagnostics:
                print("Session or CSRF cookie expired or was cleared. Reinitializing once.")
            await self.initialize()
            return await self._post_json(label, path, form)

    async def _post_json(self, label: str, path: str, form: Mapping[str, str]) -> dict[str, object]:
        cookie = self._csrf_cookie(path)
        if cookie:
            self._cookie_previously_available = True
            self.markup_token = None
        token = cookie.value if cookie else self.markup_token
        if not token:
            if self._cookie_previously_available:
                raise SessionExpired("The GeM CSRF cookie expired or was cleared.")
            raise ProbeError("No current CSRF token for the requested endpoint.")
        started = perf_counter()
        response = await self.client.post(
            path, headers=HEADERS, data={**form, FORM_FIELD: token}, follow_redirects=False
        )
        if self.diagnostics:
            note_response(label, response, started)
        if response.status_code == 429:
            check_status(response)
        reject_challenge(response)
        body = None
        mime = mime_type(response)
        if mime == "application/json" or mime.endswith("+json"):
            try:
                body = response.json()
            except ValueError:
                check_status(response)
                raise ProbeError("Invalid JSON from GeM.") from None
        if confirmed_expiration(response, body):
            raise SessionExpired("GeM explicitly rejected the CSRF token or session.")
        check_status(response)
        if mime == "text/html":
            raise ProbeError("GeM returned HTML where JSON was expected. Stopped.")
        result = read_object(body, label)
        self._observe_csrf(cookie, self._csrf_cookie(path), response)
        return result


def require_external_id(value: str) -> None:
    if not re.fullmatch(r"[0-9]{1,180}", value):
        raise ProbeError("GeM external ID must contain ASCII digits.", code="invalid_id")


async def read_listing(session: GemSession, page_number: int) -> dict[str, object]:
    if page_number < 1:
        raise ProbeError("Page numbers start at one.", code="invalid_page")
    payload: dict[str, object] = {
        "param": {"searchBid": "", "searchType": "fullText"},
        "filter": {
            "bidStatusType": "ongoing_bids",
            "byType": "all",
            "highBidValue": "",
            "byEndDate": {"from": "", "to": ""},
            "sort": "Bid-Start-Date-Latest",
        },
    }
    if page_number > 1:
        payload["page"] = page_number
    return await session.post_json(
        f"Listing page {page_number}", "/all-bids-data", {"payload": json.dumps(payload)}
    )


async def read_pdf(
    client: httpx.AsyncClient, external_id: str, *, limit: int, diagnostics: bool = False
) -> bytes:
    require_external_id(external_id)
    started = perf_counter()
    async with client.stream(
        "GET",
        f"/showbidDocument/{external_id}",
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
    if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
        raise ProbeError("Document lacks a PDF header or end marker.")
    return bytes(data)


async def read_flags(session: GemSession, external_id: str) -> tuple[bool, bool]:
    require_external_id(external_id)
    body = await session.post_json(
        "Corrigendum flags", f"/public-bid-other-details/{external_id}", {}
    )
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
