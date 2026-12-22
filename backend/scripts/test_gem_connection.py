"""One-shot GeM contract probe for an authorized direct HTTP session."""

import argparse
import asyncio
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

import httpx

# Support execution as a file as well as `python -m scripts.test_gem_connection`.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings  # noqa: E402
from app.integrations.tenders.gem_connector import (  # noqa: E402
    PAGE_SIZE,
    START_FIELDS,
    GeMDate,
    parse_listing,
    source_date,
)
from app.integrations.tenders.gem_http import (  # noqa: E402
    COOKIE as COOKIE,
)
from app.integrations.tenders.gem_http import (
    FORM_FIELD as FORM_FIELD,
)
from app.integrations.tenders.gem_http import (
    ORIGIN,
    read_flags,
    read_listing,
    read_pdf,
)
from app.integrations.tenders.gem_http import (
    GemSession as GemSession,
)
from app.integrations.tenders.gem_http import (
    ProbeError as ProbeError,
)
from app.integrations.tenders.gem_http import (
    SessionExpired as SessionExpired,
)

PDF_LIMIT = 10 * 1024 * 1024


def scalar(value: object) -> str | int | None:
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if isinstance(value, str):
        return value.strip() or None
    if type(value) is int:
        return value
    return None


@dataclass(frozen=True)
class Tender:
    external_id: str
    bid_number: str
    category: str | int | None
    ministry: str | int | None
    department: str | int | None
    quantity: str | int | None
    start_date: GeMDate
    ends_at: str | int | None


@dataclass(frozen=True)
class Page:
    total: int
    offset: int
    exact: bool | None
    fetched: int
    tenders: list[Tender]


def parse_page(body: object) -> Page:
    source_page = parse_listing(body)
    total, offset, exact, rows = (
        source_page.total,
        source_page.offset,
        source_page.total_exact,
        source_page.records,
    )
    tenders = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        external_id = scalar(row.get("b_id"))
        bid_number = scalar(row.get("b_bid_number"))
        if (
            external_id is None
            or bid_number is None
            or not str(external_id).isascii()
            or not str(external_id).isdigit()
        ):
            continue
        tenders.append(
            Tender(
                str(external_id),
                str(bid_number),
                scalar(row.get("b_category_name")),
                scalar(row.get("b_ministry_name")),
                scalar(row.get("b_department_name")),
                scalar(row.get("b_total_quantity")),
                source_date(row, START_FIELDS),
                scalar(row.get("final_end_date", row.get("b_end_date"))),
            )
        )
    return Page(total, offset, exact, len(rows), tenders)


async def fetch_page(session: GemSession, page_number: int) -> Page:
    page = await read_listing(session, page_number, parse_page)
    print(
        f"Page {page_number}: total={page.total}, exact={page.exact}, fetched={page.fetched}, "
        f"offset={page.offset}, usable={len(page.tenders)}"
    )
    csrf = session.csrf_observation
    if csrf is not None:
        print(
            f"Page {page_number} CSRF cookie: "
            f"request token changed={observed(csrf.request_token_changed)}, "
            f"response token changed={observed(csrf.response_token_changed)}, "
            f"expiration refreshed={observed(csrf.expiration_refreshed)}, "
            f"cookie reissued={observed(csrf.cookie_reissued)}"
        )
    return page


def observed(value: bool | None) -> str:
    return {True: "yes", False: "no", None: "unknown"}[value]


def compare_pages(first: Page, second: Page) -> list[str]:
    issues = []
    if (first.offset, second.offset) != (0, PAGE_SIZE):
        issues.append(
            f"Expected offsets 0 and {PAGE_SIZE}, received {first.offset} and {second.offset}."
        )
    if first.total != second.total:
        issues.append("The reported total changed between pages.")
    for number, page in enumerate((first, second), 1):
        if page.fetched != len(page.tenders):
            issues.append(f"Page {number} contains unusable records.")
        if page.exact is True:
            expected = min(PAGE_SIZE, max(0, page.total - page.offset))
            if page.fetched != expected:
                issues.append(
                    f"Page {number} expected {expected} records, returned {page.fetched}."
                )
        elif page.fetched > PAGE_SIZE:
            issues.append(f"Page {number} exceeded the observed page size of {PAGE_SIZE}.")
    ids = [row.external_id for row in first.tenders + second.tenders]
    if len(ids) != len(set(ids)):
        issues.append("Duplicate tender IDs within or across pages.")
    tenders = first.tenders + second.tenders
    times = [row.start_date.instant for row in tenders]
    if times and None in times:
        problems = Counter(
            (
                "reverse_auction"
                if "/R/" in row.bid_number
                else "bid"
                if "/B/" in row.bid_number
                else "unknown",
                row.start_date.field or "no_field",
                row.start_date.issue,
            )
            for row in tenders
            if row.start_date.issue
        )
        details = ", ".join(
            f"{kind}/{field}/{issue}={count}" for (kind, field, issue), count in problems.items()
        )
        issues.append(
            f"Indeterminate sort order. Start dates by type, field and issue ({details})."
        )
    else:
        parsed_times = [value for value in times if value is not None]
        if parsed_times != sorted(parsed_times, reverse=True):
            issues.append("Tender start dates are not in latest-first order.")
    return issues


async def download_pdf(
    client: httpx.AsyncClient,
    external_id: str,
    output: Path,
    *,
    bid_number: str = "",
) -> None:
    started = perf_counter()
    tender_type = "reverse_auction" if "/R/" in bid_number else "bid"
    data = await read_pdf(
        client, external_id, limit=PDF_LIMIT, diagnostics=True, tender_type=tender_type
    )
    sample_name = await asyncio.to_thread(save_sample, output, data)
    print(
        f"PDF: {len(data)} bytes in {perf_counter() - started:.3f}s without an existing "
        f"session. Sample: {sample_name}"
    )


def save_sample(output: Path, data: bytes) -> str:
    output.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output, prefix="gem-", suffix=".pdf", delete=False) as sample:
        sample.write(data)
        return Path(sample.name).name


async def check_corrigendum(session: GemSession, external_id: str) -> None:
    corrigendum, representation = await read_flags(session, external_id)
    print(f"Corrigendum: {corrigendum}. Representation: {representation}.")


async def run_listing(session: GemSession) -> tuple[Page, list[str]]:
    await session.initialize()
    print(f"Initial CSRF cookie received: {observed(session.listing_cookie_available())}")
    first = await fetch_page(session, 1)
    second = await fetch_page(session, 2)
    issues = compare_pages(first, second)
    for issue in issues:
        print(f"Pagination or sorting finding: {issue}")
    if not issues:
        print("Verified offsets, record counts, distinct IDs, and latest-first order.")
    return first, issues


async def run(client: httpx.AsyncClient, pdf_client: httpx.AsyncClient, output: Path) -> int:
    session = GemSession(client)
    first, issues = await run_listing(session)
    if not first.tenders:
        raise ProbeError("The first page did not contain a usable tender.")
    await download_pdf(
        pdf_client,
        first.tenders[0].external_id,
        output,
        bid_number=first.tenders[0].bid_number,
    )
    await check_corrigendum(session, first.tenders[0].external_id)
    return int(bool(issues))


async def run_live() -> int:
    settings = Settings()

    async def authorize(_request: httpx.Request) -> None:
        if not settings.gem_remote_enabled:
            raise ProbeError(
                "Live GeM access is disabled in backend settings.", code="access_disabled"
            )

    async with httpx.AsyncClient(
        base_url=ORIGIN,
        timeout=httpx.Timeout(15, connect=settings.gem_connect_timeout_seconds),
        trust_env=False,
        event_hooks={"request": [authorize]},
    ) as client:
        _, issues = await run_listing(GemSession(client))
        return int(bool(issues))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live-approved",
        action="store_true",
        help="Run only the live two-page listing probe after GeM confirms permission.",
    )
    if not parser.parse_args().live_approved:
        print("Live probe skipped. Automated access requires GeM confirmation.")
        return 2
    try:
        return asyncio.run(run_live())
    except ProbeError as error:
        print(f"GeM probe stopped. {error}")
    except (httpx.HTTPError, OSError) as error:
        print(f"GeM probe stopped. {type(error).__name__}.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
