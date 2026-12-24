import asyncio
import json
from collections.abc import Callable
from http import cookiejar
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest

from scripts import test_gem_connection as probe

PDF = b"%PDF-1.7\nsynthetic fixture\n%%EOF\n"


def client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=probe.ORIGIN, transport=httpx.MockTransport(handler))


def csrf_header(token: str, *, path: str = "/") -> tuple[str, str]:
    return (
        "Set-Cookie",
        f"{probe.COOKIE}={token}; Max-Age=1200; Domain=.gem.gov.in; Path={path}; HttpOnly; Secure",
    )


def session_page(cookie: str | None = None, html: str = "<h1>Bids</h1>") -> httpx.Response:
    headers = [("Content-Type", "text/html")]
    if cookie:
        headers.extend(
            (
                ("Set-Cookie", "synthetic_session=fixture; Secure; Path=/; HttpOnly"),
                csrf_header(cookie),
                ("Set-Cookie", "synthetic_edge=edge-fixture; Secure; Path=/"),
            )
        )
    return httpx.Response(200, headers=headers, text=html)


def listing(
    offset: int, tender: int, start: str, *, count: int = 1, total: int = 11
) -> dict[str, object]:
    return {
        "status": 1,
        "response": {
            "response": {
                "numFound": total,
                "start": offset,
                "numFoundExact": True,
                "docs": [
                    {
                        "b_id": identifier,
                        "b_bid_number": f"FIXTURE-BID-{identifier}",
                        "b_category_name": ["Services"],
                        "b_ministry_name": "Example ministry",
                        "b_department_name": "Example department",
                        "b_total_quantity": 5,
                        "final_start_date": start,
                        "final_end_date": "2026-12-31T00:00:00Z",
                    }
                    for identifier in range(tender, tender + count)
                ],
            }
        },
    }


def form(request: httpx.Request) -> dict[str, list[str]]:
    return parse_qs(request.content.decode())


async def test_mocked_full_probe_validates_session_pages_and_pdf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        seen.append((request.method, path))
        if path == "/all-bids":
            assert "cookie" not in request.headers
            return httpx.Response(302, headers={"location": "/all-bids/"})
        if path == "/all-bids/":
            return session_page("synthetic-initial")
        assert "synthetic_session=fixture" in request.headers["cookie"]
        assert request.headers["origin"] == probe.ORIGIN
        assert request.headers["referer"] == f"{probe.ORIGIN}/all-bids"
        assert request.headers["x-requested-with"] == "XMLHttpRequest"
        assert request.headers["content-type"] == "application/x-www-form-urlencoded; charset=UTF-8"
        fields = form(request)
        if path == "/public-bid-other-details/101":
            assert fields == {probe.FORM_FIELD: ["synthetic-rotated"]}
            return httpx.Response(
                200,
                json={
                    "status": 1,
                    "code": 200,
                    "response": {"corrigendum": True, "representation": False},
                },
            )
        assert path == "/all-bids-data"
        payload = json.loads(fields["payload"][0])
        assert payload["param"] == {"searchBid": "", "searchType": "fullText"}
        assert payload["filter"] == {
            "bidStatusType": "ongoing_bids",
            "byType": "all",
            "highBidValue": "",
            "byEndDate": {"from": "", "to": ""},
            "sort": "Bid-Start-Date-Latest",
        }
        if "page" not in payload:
            assert fields[probe.FORM_FIELD] == ["synthetic-initial"]
            return httpx.Response(
                200,
                json=listing(0, 101, "2026-12-03T19:00:00+05:30", count=10),
                headers=[csrf_header("synthetic-rotated")],
            )
        assert payload["page"] == 2
        assert fields[probe.FORM_FIELD] == ["synthetic-rotated"]
        return httpx.Response(200, json=listing(10, 91, "2026-12-02T19:00:00Z"))

    def pdf_handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        assert request.url.path == "/showbidDocument/101"
        assert "cookie" not in request.headers
        return httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=PDF)

    async with client(handler) as session, client(pdf_handler) as document:
        assert await probe.run(session, document, tmp_path) == 0
    assert seen == [
        ("GET", "/all-bids"),
        ("GET", "/all-bids/"),
        ("POST", "/all-bids-data"),
        ("POST", "/all-bids-data"),
        ("GET", "/showbidDocument/101"),
        ("POST", "/public-bid-other-details/101"),
    ]
    samples = await asyncio.to_thread(lambda: list(tmp_path.glob("*.pdf")))
    (sample,) = samples
    assert await asyncio.to_thread(sample.read_bytes) == PDF
    captured = capsys.readouterr().out
    for secret in ("synthetic-initial", "synthetic-rotated", "synthetic_session=fixture"):
        assert secret not in captured
    assert "total=11" in captured and "offset=10" in captured
    assert "latest-first" in captured and "Corrigendum: True" in captured
    assert "response token changed=yes" in captured
    assert "request token changed=yes" in captured


async def test_missing_cookie_and_html_token_stops_after_get() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return session_page()

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError, match="No CSRF cookie"):
            await probe.GemSession(session).initialize()


@pytest.mark.parametrize(
    "html",
    [
        f'<input type="hidden" name="{probe.FORM_FIELD}" value="fixture-html">',
        '<meta name="csrf-token" content="fixture-html">',
        '<meta name="CSRF_TOKEN" content="fixture-html">',
        '<input type="HIDDEN" id="csrf_bd_gem_nk" value="fixture-html">',
        '<script type="application/json">{"csrf_bd_gem_nk":"fixture-html"}</script>',
        '<script>const csrf_bd_gem_nk = "fixture-html";</script>',
    ],
)
async def test_recognized_html_fallback(html: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return session_page(html=html)
        assert form(request)[probe.FORM_FIELD] == ["fixture-html"]
        return httpx.Response(200, json=listing(0, 101, "2026-12-03"))

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        assert (await probe.fetch_page(gem, 1)).total == 11


@pytest.mark.parametrize("persistent", [False, True])
async def test_session_expiration_reinitializes_at_most_once(persistent: bool) -> None:
    events = []

    def handler(request: httpx.Request) -> httpx.Response:
        events.append(request.method)
        if request.method == "GET":
            assert "cookie" not in request.headers
            return session_page(f"fixture-at-{len(events)}")
        assert form(request)[probe.FORM_FIELD] == [f"fixture-at-{len(events) - 1}"]
        if len(events) == 2 or persistent:
            return httpx.Response(403, json={"status": 0, "message": "Session expired"})
        return httpx.Response(200, json=listing(0, 101, "2026-12-03"))

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        if persistent:
            with pytest.raises(probe.SessionExpired):
                await probe.fetch_page(gem, 1)
        else:
            assert (await probe.fetch_page(gem, 1)).offset == 0
        assert events == ["GET", "POST", "GET", "POST"]


@pytest.mark.parametrize(
    ("status", "mime", "body", "error"),
    [
        (200, "application/json", "{", "Invalid JSON"),
        (200, "application/json", '{"status":0,"message":"internal"}', "application-level failure"),
        (200, "text/html", "<h1>Unavailable</h1>", "returned HTML"),
        (403, "text/html", "<title>Access denied</title>", "access restriction"),
        (403, "application/json", '{"message":"Forbidden"}', "HTTP 403"),
        (429, "text/html", "limit", "no earlier than 60 seconds"),
        (500, "text/html", "unavailable", "HTTP 500"),
        (502, "text/html", "unavailable", "HTTP 502"),
        (503, "text/html", "unavailable", "HTTP 503"),
        (504, "text/html", "unavailable", "HTTP 504"),
    ],
)
async def test_listing_errors_stop_without_retry(
    status: int, mime: str, body: str, error: str
) -> None:
    methods = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET":
            return session_page("fixture-csrf")
        return httpx.Response(
            status, text=body, headers={"Content-Type": mime, "Retry-After": "60"}
        )

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        with pytest.raises(probe.ProbeError, match=error):
            await probe.fetch_page(gem, 1)
    assert methods == ["GET", "POST"]


async def test_cross_origin_redirect_is_not_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "bidplus.gem.gov.in"
        return httpx.Response(302, headers={"location": "https://example.test/all-bids"})

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError, match="redirect leaves"):
            await probe.GemSession(session).initialize()


async def test_timeout_is_not_retried() -> None:
    methods = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        raise httpx.ReadTimeout("synthetic timeout")

    async with client(handler) as session:
        with pytest.raises(httpx.ReadTimeout):
            await probe.GemSession(session).initialize()
    assert methods == ["GET"]


@pytest.mark.parametrize(
    ("status", "mime", "content", "error"),
    [
        (200, "text/html", PDF, "application/pdf"),
        (200, "application/pdf", b"not a PDF", "PDF header"),
        (200, "application/pdf", b"%PDF-1.7\ntruncated", "end marker"),
        (200, "application/pdf", b"%PDF-1.7" + b"a" * 50 + b"%%EOF", "sample limit"),
        (403, "application/pdf", PDF, "Access restricted"),
    ],
)
async def test_pdf_rejection_saves_no_sample(
    status: int,
    mime: str,
    content: bytes,
    error: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(probe, "PDF_LIMIT", 40)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"content-type": mime}, content=content)

    async with client(handler) as document:
        with pytest.raises(probe.ProbeError, match=error):
            await probe.download_pdf(document, "101", tmp_path)
    assert await asyncio.to_thread(lambda: list(tmp_path.iterdir())) == []


def test_page_comparison_reports_wrong_offset_duplicate_and_sort() -> None:
    first = probe.parse_page(listing(0, 101, "2026-12-01T20:00:00+05:30"))
    second = probe.parse_page(listing(9, 101, "2026-12-01T15:00:00Z"))
    findings = probe.compare_pages(first, second)
    assert len(findings) == 5
    assert "offsets" in findings[0]
    assert "expected 10 records" in findings[1]
    assert "expected 2 records" in findings[2]
    assert "Duplicate" in findings[3]
    assert "latest-first" in findings[4]


def test_empty_docs_and_missing_optional_values() -> None:
    empty = {"response": {"response": {"numFound": 0, "start": 0, "docs": []}}}
    assert probe.parse_page(empty).tenders == []
    sparse = {
        "response": {
            "response": {
                "numFound": 2,
                "start": 0,
                "docs": [{"b_id": "101", "b_bid_number": "FIXTURE-BID"}, {}],
            }
        }
    }
    page = probe.parse_page(sparse)
    assert page.fetched == 2
    assert len(page.tenders) == 1
    assert page.tenders[0].department is None


@pytest.mark.parametrize("elapsed", [0, 30])
async def test_listing_only_cookie_1200_lifetime_and_unchanged_token_renewal(
    elapsed: int, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    started = 1_800_000_000
    now = started
    monkeypatch.setattr(cookiejar, "time", SimpleNamespace(time=lambda: now))
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal now
        methods.append(request.method)
        if request.method == "GET":
            assert request.url.path == "/all-bids"
            assert "cookie" not in request.headers
            return session_page("unchanged-fixture-csrf")
        assert request.url.path == "/all-bids-data"
        assert "synthetic_session=fixture" in request.headers["cookie"]
        assert "synthetic_edge=edge-fixture" in request.headers["cookie"]
        assert form(request)[probe.FORM_FIELD] == ["unchanged-fixture-csrf"]
        current = next(cookie for cookie in session.cookies.jar if cookie.name == probe.COOKIE)
        assert (current.domain, current.path, current.secure) == (".gem.gov.in", "/", True)
        assert current.has_nonstandard_attr("HttpOnly")
        payload = json.loads(form(request)["payload"][0])
        if len(methods) == 2:
            assert "page" not in payload
            assert current.expires == started + 1200
            now += elapsed
            body = listing(0, 101, "2026-12-03T00:00:00Z", count=10)
        else:
            assert payload["page"] == 2
            assert current.expires == started + elapsed + 1200
            now += elapsed
            body = listing(10, 91, "2026-12-02T00:00:00Z")
        return httpx.Response(200, json=body, headers=[csrf_header("unchanged-fixture-csrf")])

    async with client(handler) as session:
        first, issues = await probe.run_listing(probe.GemSession(session))
    assert methods == ["GET", "POST", "POST"]
    assert not issues and first.total == 11 and first.fetched == 10
    captured = capsys.readouterr().out
    assert "Initial CSRF cookie received: yes" in captured
    assert "request token changed=no, response token changed=no" in captured
    assert captured.count("expiration refreshed=yes, cookie reissued=yes") == 2
    assert "total=11, exact=True, fetched=1, offset=10" in captured
    assert not any(
        value in captured for value in ("unchanged-fixture-csrf", "edge-fixture", "=fixture")
    )


async def test_locally_expired_cookie_refreshes_before_post_only_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 1_800_000_000
    monkeypatch.setattr(cookiejar, "time", SimpleNamespace(time=lambda: now))
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET":
            assert "cookie" not in request.headers
            return session_page(f"fixture-{len(methods)}")
        assert form(request)[probe.FORM_FIELD] == ["fixture-2"]
        assert f"{probe.COOKIE}=fixture-2" in request.headers["cookie"]
        return httpx.Response(200, json=listing(0, 101, "2026-12-03"))

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        now += 1201
        await probe.fetch_page(gem, 1)
        now += 1201
        with pytest.raises(probe.SessionExpired):
            await probe.fetch_page(gem, 2)
    assert methods == ["GET", "GET", "POST"]


async def test_ambiguous_csrf_cookies_are_rejected_without_sending_a_post() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(
            200,
            text="<h1>Bids</h1>",
            headers=[
                ("Content-Type", "text/html"),
                csrf_header("fixture-at-root"),
                csrf_header("fixture-at-listing", path="/all-bids-data"),
            ],
        )

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError, match="Multiple CSRF cookies"):
            await probe.GemSession(session).initialize()


async def test_initial_challenge_stops_even_with_csrf_cookie() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return session_page("fixture", html="<title>Just a moment</title>")

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError, match="access restriction"):
            await probe.run_listing(probe.GemSession(session))


async def test_rate_limit_with_html_challenge_keeps_retry_after_without_retry() -> None:
    methods = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET":
            return session_page("fixture")
        return httpx.Response(
            429,
            text="<title>Access denied</title>",
            headers={"Content-Type": "text/html", "Retry-After": "120"},
        )

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError) as error:
            await probe.run_listing(probe.GemSession(session))
    assert error.value.code == "rate_limited" and error.value.retry_after == 120
    assert methods == ["GET", "POST"]


def test_short_listing_validates_empty_second_page() -> None:
    first = probe.parse_page(listing(0, 101, "2026-12-03T00:00:00Z", total=1))
    second = probe.parse_page(listing(10, 91, "2026-12-02", count=0, total=1))
    assert probe.compare_pages(first, second) == []


@pytest.mark.parametrize("field", ["numFound", "start", "docs"])
def test_missing_required_listing_metadata_is_rejected(field: str) -> None:
    body = {"numFound": 0, "start": 0, "docs": []}
    del body[field]
    with pytest.raises(probe.ProbeError, match="Unexpected GeM listing metadata"):
        probe.parse_page({"response": {"response": body}})


@pytest.mark.parametrize("mime", ["application/json", "text/html; charset=UTF-8"])
async def test_two_page_probe_accepts_gem_json_regardless_of_header(
    mime: str, capsys: pytest.CaptureFixture[str]
) -> None:
    methods = []
    byte_counts = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET":
            return session_page("fixture+a/=")
        assert request.url.path == "/all-bids-data"
        assert request.headers["content-type"] == "application/x-www-form-urlencoded; charset=UTF-8"
        assert f"{probe.COOKIE}=fixture+a/=" in request.headers["cookie"]
        fields = form(request)
        assert set(fields) == {"payload", probe.FORM_FIELD}
        assert fields[probe.FORM_FIELD] == ["fixture+a/="]
        assert b"csrf_bd_gem_nk=fixture%2Ba%2F%3D" in request.content
        payload = json.loads(fields["payload"][0])
        if len(methods) == 2:
            assert "page" not in payload
            response = listing(0, 101, "2026-12-03T00:00:00Z", count=10)
        else:
            assert payload["page"] == 2
            response = listing(10, 91, "2026-12-02T00:00:00Z")
        result = httpx.Response(200, json=response, headers={"Content-Type": mime})
        byte_counts.append(len(result.content))
        return result

    async with client(handler) as session:
        first, issues = await probe.run_listing(probe.GemSession(session))
    assert methods == ["GET", "POST", "POST"]
    assert not issues and first.total == 11
    output = capsys.readouterr().out
    assert output.count("json=yes, classification=valid_json") == 2
    assert f"Content-Type={mime.lower()}" in output
    for count in byte_counts:
        assert f"body_bytes={count}" in output
    assert f"url={probe.ORIGIN}/all-bids-data" in output
    assert all(secret not in output for secret in ("fixture+a/=", "fixture%2B", "FIXTURE-BID"))


@pytest.mark.parametrize(
    ("mime", "body", "classification", "title", "error", "preview"),
    [
        (
            "text/html",
            "<html><title>Error</title><p>private-body</p></html>",
            "html",
            "error",
            "returned HTML",
            "<html>[redacted]",
        ),
        (
            "text/html; charset=UTF-8",
            '<html data-secret="private-attr"><title>private-title</title>'
            "<p>private-body</p></html>",
            "html",
            "[redacted]",
            "returned HTML",
            "<html>[redacted]",
        ),
        (
            "application/json",
            "<html><title>Just a moment</title><p>private-body</p></html>",
            "security_challenge",
            "just a moment",
            "access restriction",
            "<html>[redacted]",
        ),
        (
            "text/html",
            '{"csrf_token":"private-body"',
            "malformed_json",
            "-",
            "Invalid JSON",
            "{[redacted]",
        ),
        (
            "text/html",
            '{"response":{"response":{"docs":[],"private":"private-body"}}}',
            "unexpected_json",
            "-",
            "Unexpected GeM listing metadata",
            None,
        ),
        ("application/json", "null", "unexpected_json", "-", "Expected an object", None),
    ],
)
async def test_response_classification_and_redacted_diagnostics(
    mime: str,
    body: str,
    classification: str,
    title: str,
    error: str,
    preview: str | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    methods = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        if request.method == "GET":
            return session_page("private-cookie")
        request.url = request.url.copy_merge_params({"session": "private-query"})
        return httpx.Response(
            200,
            text=body,
            headers={"Content-Type": mime, "Set-Cookie": "private-header=private-cookie"},
        )

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        with pytest.raises(probe.ProbeError, match=error):
            await probe.fetch_page(gem, 1)
    assert methods == ["GET", "POST"]
    output = capsys.readouterr().out
    assert f"Content-Type={mime.lower()}, body_bytes={len(body.encode())}" in output
    assert f"url={probe.ORIGIN}/all-bids-data," in output
    assert f"classification={classification}, html_title={title}" in output
    if preview:
        assert "json=no" in output and f"preview={preview}" in output
    else:
        assert "json=yes" in output and "preview=" not in output
    assert "private-" not in output


@pytest.mark.parametrize(
    ("html", "code"),
    [
        (
            '<meta name="csrf-token" content="fixture-one">'
            '<input type="hidden" name="csrf_bd_gem_nk" value="fixture-two">',
            "ambiguous_csrf",
        ),
        ('<script>// var csrf_bd_gem_nk = "fixture-one";</script>', "missing_csrf"),
        ("<script>var csrf_bd_gem_nk = token();</script>", "missing_csrf"),
        ('<title>Login</title><meta name="csrf-token" content="fixture-one">', "access_restricted"),
    ],
)
async def test_unsafe_session_markup_never_posts(html: str, code: str, capsys) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return session_page(html=html)

    async with client(handler) as session:
        with pytest.raises(probe.ProbeError) as error:
            await probe.GemSession(session).initialize()
    assert error.value.code == code
    assert "fixture-one" not in str(error.value) + capsys.readouterr().out


async def test_nonstandard_peer_cookie_does_not_hide_valid_scoped_csrf() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200,
                text="<h1>Bids</h1>",
                headers=[
                    ("Content-Type", "text/html"),
                    ("Set-Cookie", "edge[0]=fixture; Secure; Path=/"),
                    csrf_header("fixture-token", path="/all-bids-data"),
                ],
            )
        assert "edge[0]=" in request.headers["cookie"]
        assert form(request)[probe.FORM_FIELD] == ["fixture-token"]
        return httpx.Response(200, json=listing(0, 101, "2026-12-03"))

    async with client(handler) as session:
        gem = probe.GemSession(session)
        await gem.initialize()
        assert (await probe.fetch_page(gem, 1)).total == 11
