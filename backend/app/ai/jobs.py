import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic_ai.usage import RunUsage
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.context import Evidence, batches, bound, encode
from app.ai.intelligence import consolidate, validate
from app.ai.provider import AnalysisError, Provider, request_batch
from app.ai.repository import snapshot, source_pages
from app.ai.schemas import AnalysisResult, Finding
from app.core.config import Settings
from app.db.models.analysis import TenderAnalysis

SESSIONS = async_sessionmaker[AsyncSession]


async def claim_job(session: AsyncSession, settings: Settings) -> tuple[UUID, UUID] | None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('tenderpilot-ai-concurrency'))")
    )
    now = datetime.now(UTC)
    expired = (TenderAnalysis.status == "processing", TenderAnalysis.lease_until <= now)
    await session.execute(
        update(TenderAnalysis)
        .where(*expired, TenderAnalysis.attempts > settings.ai_max_retries)
        .values(
            status="failed",
            finished_at=now,
            claim=None,
            lease_until=None,
            error_code="lease_expired",
        )
    )
    active = await session.scalar(
        select(func.count())
        .select_from(TenderAnalysis)
        .where(
            TenderAnalysis.status == "processing",
            TenderAnalysis.lease_until > now,
        )
    )
    if (active or 0) >= settings.ai_max_concurrent_jobs:
        return None
    row = await session.scalar(
        select(TenderAnalysis)
        .where(
            TenderAnalysis.attempts <= settings.ai_max_retries,
            TenderAnalysis.available_at <= now,
            or_(TenderAnalysis.status == "queued", TenderAnalysis.lease_until <= now),
            TenderAnalysis.status.in_(("queued", "processing")),
        )
        .order_by(TenderAnalysis.available_at, TenderAnalysis.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is None:
        return None
    claim = uuid4()
    row.status, row.started_at, row.claim = "processing", now, claim
    row.attempts += 1
    row.lease_until = now + timedelta(seconds=settings.ai_request_timeout + 45)
    return row.id, claim


async def owned(session: AsyncSession, job: UUID, claim: UUID) -> TenderAnalysis:
    row = await session.scalar(
        select(TenderAnalysis)
        .where(
            TenderAnalysis.id == job,
            TenderAnalysis.claim == claim,
        )
        .with_for_update()
    )
    if row is None or row.lease_until is None or row.lease_until <= datetime.now(UTC):
        raise AnalysisError("lease_lost")
    return row


async def reserve(
    session: AsyncSession,
    settings: Settings,
    provider: Provider,
    job: UUID,
    claim: UUID,
    inputs: int,
    remaining_batches: int,
) -> int:
    row = await owned(session, job, claim)
    remaining = settings.ai_max_output_tokens - row.reserved_output
    slots = min(remaining_batches, max(1, settings.ai_max_requests - row.requests))
    outputs = min(remaining, max(256, remaining // slots))
    maximum = provider.price(settings, row.reserved_input + inputs, row.reserved_output + outputs)
    if (
        row.requests >= settings.ai_max_requests
        or row.reserved_input + inputs > settings.ai_max_input_tokens
        or outputs < 256
        or (
            maximum is not None
            and settings.ai_max_cost_per_analysis is not None
            and maximum > settings.ai_max_cost_per_analysis
        )
    ):
        raise AnalysisError("budget_exhausted")
    row.requests += 1
    row.reserved_input += inputs
    row.reserved_output += outputs
    row.lease_until = datetime.now(UTC) + timedelta(seconds=settings.ai_request_timeout + 45)
    return outputs


async def account(
    sessions: SESSIONS,
    settings: Settings,
    provider: Provider,
    job: UUID,
    claim: UUID,
    usage: RunUsage,
    reservation: tuple[int, int],
    *,
    completed: bool,
) -> None:
    async with sessions.begin() as session:
        row = await owned(session, job, claim)
        row.input_tokens += usage.input_tokens
        row.output_tokens += usage.output_tokens
        row.cached_tokens += usage.cache_read_tokens
        if completed:
            row.reserved_input += usage.input_tokens - reservation[0]
            row.reserved_output += usage.output_tokens - reservation[1]
        row.estimated_cost = provider.price(settings, row.input_tokens, row.output_tokens)


async def extract_batches(
    sessions: SESSIONS,
    settings: Settings,
    provider: Provider,
    job: UUID,
    claim: UUID,
    planned: list[list[Evidence]],
    metadata: dict[str, object],
) -> tuple[list[Finding], int, set[str], set[str], list[str]]:
    findings: list[Finding] = []
    invalid = 0
    observed: set[str] = set()
    omitted: set[str] = set()
    warnings: list[str] = []
    for index, batch in enumerate(planned):
        payload = encode(batch, metadata)
        inputs = bound(payload)
        try:
            async with sessions.begin() as session:
                outputs = await reserve(
                    session, settings, provider, job, claim, inputs, len(planned) - index
                )
            usage = RunUsage()
            accepted = False
            try:
                extracted = await request_batch(
                    provider,
                    settings,
                    payload,
                    usage,
                    output_limit=outputs,
                    input_limit=inputs,
                )
                accepted = True
            finally:
                await account(
                    sessions,
                    settings,
                    provider,
                    job,
                    claim,
                    usage,
                    (inputs, outputs),
                    completed=accepted,
                )
        except AnalysisError as error:
            if not observed:
                raise
            warnings.append(f"Processing stopped: {error.code.replace('_', ' ')}.")
            omitted.update(block.page_key for remaining in planned[index:] for block in remaining)
            break
        validated, rejected = validate(extracted, batch)
        findings.extend(validated)
        invalid += rejected
        observed.update(block.page_key for block in batch)
    return findings, invalid, observed, omitted, warnings


async def analyze(sessions: SESSIONS, settings: Settings, job: UUID, claim: UUID) -> AnalysisResult:
    async with sessions.begin() as session:
        # A consistent snapshot ties the exact prompt content to the queued fingerprint.
        await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        row = await owned(session, job, claim)
        snap = await snapshot(session, row.tender_id, settings)
        if snap.signature != row.fingerprint:
            raise AnalysisError("source_changed")
        if snap.reason or snap.provider is None:
            raise AnalysisError(snap.reason or "provider_configuration_missing")
        pages, available, omitted = await source_pages(session, snap)
    planned, _, skipped = batches(pages, snap.metadata, settings.ai_batch_tokens)
    if not planned:
        raise AnalysisError("no_usable_source")
    findings, invalid, observed, unfinished, warnings = await extract_batches(
        sessions,
        settings,
        snap.provider,
        job,
        claim,
        planned,
        snap.metadata,
    )
    if not findings:
        warnings.append("No supported requirements were extracted.")
    return consolidate(
        findings,
        snap.metadata,
        available,
        observed,
        omitted | skipped | unfinished,
        invalid,
        [*snap.warnings, *warnings],
    )


async def process_one(sessions: SESSIONS, settings: Settings) -> bool:
    try:
        from app.ai.provider import provider_for

        provider_for(settings)
    except AnalysisError:
        return False
    async with sessions.begin() as session:
        lease = await claim_job(session, settings)
    if lease is None:
        return False
    job, claim = lease
    result, error = None, None
    try:
        result = await analyze(sessions, settings, job, claim)
    except AnalysisError as exc:
        error = exc
    except asyncio.CancelledError:
        # Lease expiry triggers recovery without releasing an in-flight paid reservation.
        raise
    except Exception:
        error = AnalysisError("analysis_failed")
    try:
        async with sessions.begin() as session:
            row = await owned(session, job, claim)
            row.claim, row.lease_until = None, None
            now = datetime.now(UTC)
            if result is not None:
                row.result = result.model_dump(mode="json")
                row.citation_failures = result.invalid_findings
                row.status = "partial" if result.warnings else "completed"
                row.finished_at = now
                row.error_code = None
            elif error is not None:
                row.error_code = error.code
                if (
                    error.retry
                    and row.attempts <= settings.ai_max_retries
                    and row.requests < settings.ai_max_requests
                ):
                    row.status = "queued"
                    row.available_at = now + timedelta(
                        seconds=min(300, 10 * 2 ** (row.attempts - 1))
                    )
                else:
                    row.status = "stale" if error.code == "source_changed" else "failed"
                    row.finished_at = now
    except AnalysisError:
        pass
    return True
