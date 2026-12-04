"""Read only the latest associated document versions and persist private analysis jobs."""

import json
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from typing import cast as type_cast
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Text, cast, func, literal, select, tuple_
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.ai.context import PROMPT_VERSION, SCHEMA_VERSION, SourcePage
from app.ai.provider import SYNTHETIC_SOURCE, AnalysisError, Provider, provider_for
from app.ai.schemas import AnalysisInfo, AnalysisOverview, AnalysisResult, Stage, UsageMetrics
from app.core.config import Settings
from app.db.models.analysis import TenderAnalysis
from app.db.models.document import DocumentPage, DocumentVersion
from app.db.models.tender import Tender, TenderCorrigendum, TenderDocument

ELIGIBLE = {"completed", "partial"}
MAX_CONTEXT_BYTES = 1_500_000
IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Snapshot:
    tender_id: UUID
    metadata: dict[str, Any]
    signature: str
    versions: list[UUID]
    warnings: list[str]
    reason: str | None
    provider: Provider | None


def digest(data: object) -> str:
    return sha256(
        json.dumps(data, sort_keys=True, default=str, ensure_ascii=False).encode()
    ).hexdigest()


async def snapshot(session: AsyncSession, tender_id: UUID, settings: Settings) -> Snapshot:
    result = await snapshots(session, {tender_id}, settings)
    if tender_id not in result:
        raise AnalysisError("tender_not_found")
    return result[tender_id]


async def snapshots(
    session: AsyncSession, tender_ids: set[UUID], settings: Settings
) -> dict[UUID, Snapshot]:
    if not tender_ids:
        return {}
    tenders = (
        await session.scalars(
            select(Tender)
            .where(Tender.id.in_(tender_ids))
            .options(
                defer(Tender.raw_metadata),
                defer(Tender.search_vector),
                defer(Tender.description),
            )
        )
    ).all()
    latest = (
        select(
            TenderDocument.tender_id,
            TenderDocument.id.label("document_id"),
            TenderDocument.document_type,
            TenderDocument.processing_status,
            DocumentVersion.id.label("version_id"),
            DocumentVersion.sha256,
            DocumentVersion.extractor,
            DocumentVersion.status,
            DocumentVersion.page_count,
            DocumentVersion.version_number,
        )
        .outerjoin(DocumentVersion)
        .where(TenderDocument.tender_id.in_(tender_ids))
        .distinct(TenderDocument.id)
        .order_by(TenderDocument.id, DocumentVersion.version_number.desc())
        .subquery()
    )
    # Hash exact page data in the database. Status polling does not transfer source text.
    pages = (
        select(
            DocumentPage.version_id,
            func.md5(
                func.string_agg(
                    func.md5(
                        cast(
                            func.jsonb_build_array(
                                DocumentPage.page_number,
                                DocumentPage.original_text,
                                DocumentPage.normalized_text,
                                DocumentPage.tables,
                                DocumentPage.warnings,
                                DocumentPage.method,
                            ),
                            Text,
                        )
                    ),
                    aggregate_order_by(literal("|"), DocumentPage.page_number),
                )
            ).label("text_signature"),
        )
        .join(latest, latest.c.version_id == DocumentPage.version_id)
        .group_by(DocumentPage.version_id)
        .subquery()
    )
    rows = (
        (
            await session.execute(
                select(latest, pages.c.text_signature)
                .outerjoin(pages, latest.c.version_id == pages.c.version_id)
                .order_by(latest.c.document_id)
            )
        )
        .mappings()
        .all()
    )
    corrections = (
        await session.execute(
            select(
                TenderCorrigendum.tender_id,
                TenderCorrigendum.id,
                TenderCorrigendum.external_id,
                TenderCorrigendum.published_on,
                TenderCorrigendum.title,
                TenderCorrigendum.url,
            )
            .where(TenderCorrigendum.tender_id.in_(tender_ids))
            .order_by(TenderCorrigendum.id)
        )
    ).all()

    documents_by_tender: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        data = dict(row)
        documents_by_tender[data.pop("tender_id")].append(data)
    corrections_by_tender: dict[UUID, list[list[Any]]] = defaultdict(list)
    for tender_id, *fields in corrections:
        corrections_by_tender[tender_id].append(fields)
    return {
        tender.id: assemble_snapshot(
            tender, documents_by_tender[tender.id], corrections_by_tender[tender.id], settings
        )
        for tender in tenders
    }


def assemble_snapshot(
    tender: Tender, rows: list[dict[str, Any]], corrections: list[list[Any]], settings: Settings
) -> Snapshot:
    metadata = {
        "title": tender.title[:300],
        "reference": tender.reference_number,
        "tender_type": tender.tender_type,
        "department": tender.department,
        "starts_on": tender.published_on.isoformat()
        if tender.source_key == "gem" and tender.published_on
        else None,
        "closes_on": tender.closes_at.astimezone(IST).date().isoformat()
        if tender.source_key == "gem" and tender.closes_at
        else None,
    }
    versions: list[UUID] = [
        row["version_id"] for row in rows if row["status"] in ELIGIBLE and row["text_signature"]
    ]
    warnings = []
    if any(row["status"] == "ocr_required" for row in rows):
        warnings.append("One or more documents require OCR.")
    if any(row["status"] == "partial" for row in rows):
        warnings.append("One or more documents were only partially extracted.")
    if any(row["status"] not in ELIGIBLE for row in rows):
        warnings.append("One or more document references are missing usable text.")
    if corrections:
        warnings.append(
            "Review recorded corrigenda and confirm their text is attached and processed."
        )
    model = None
    reason = None
    try:
        model = provider_for(settings)
        if model.name == "mock" and tender.source_key != SYNTHETIC_SOURCE:
            reason = "mock_requires_synthetic_tender"
        # Stored PDFs are private independently of the tender's listing status.
        if model.name != "mock" and not settings.ai_allow_private_documents:
            reason = "private_processing_not_authorized"
    except AnalysisError as exc:
        reason = exc.code
    if reason is None and not versions:
        reason = "no_processed_documents"
    signature = digest(
        {
            "metadata": {
                **metadata,
                "source": tender.source_key,
                "visible": tender.catalog_visible,
                "ministry": tender.ministry,
                "quantity": tender.quantity,
                "category": tender.category_id,
                "emd": tender.emd,
                "value": tender.estimated_value,
                "starts": tender.starts_at,
                "closes": tender.closes_at,
                "status": tender.source_status,
                "parent": tender.parent_reference,
            },
            "documents": [dict(row) for row in rows],
            "corrigenda": [list(row) for row in corrections],
            "provider": settings.ai_provider,
            "model": model.model if model else settings.llm_model,
            "prompt_version": PROMPT_VERSION,
            "schema_version": SCHEMA_VERSION,
            "type": "intelligence",
            "limits": [
                settings.ai_batch_tokens,
                settings.ai_max_input_tokens,
                settings.ai_max_output_tokens,
                settings.ai_max_requests,
                settings.ai_max_cost_per_analysis,
                settings.ai_input_price_per_million,
                settings.ai_output_price_per_million,
            ],
        }
    )
    return Snapshot(tender.id, metadata, signature, versions, warnings, reason, model)


async def source_pages(
    session: AsyncSession, snap: Snapshot
) -> tuple[list[SourcePage], set[str], set[str]]:
    version = DocumentPage.version_id
    page = DocumentPage.page_number
    sizes = (
        await session.execute(
            select(
                version,
                page,
                func.octet_length(DocumentPage.original_text),
                func.octet_length(cast(DocumentPage.tables, Text)),
            )
            .where(version.in_(snap.versions))
            .order_by(version, page)
        )
    ).all()
    include: list[tuple[UUID, int]] = []
    available: set[str] = set()
    omitted: set[str] = set()
    size = 0
    for key, number, text_size, table_size in sizes:
        name = f"{key}:{number}"
        available.add(name)
        total = text_size + table_size
        if size + total > MAX_CONTEXT_BYTES or len(include) >= 1200:
            omitted.add(name)
            continue
        size += total
        include.append((key, number))
    rows = (
        await session.execute(
            select(
                DocumentPage,
                DocumentVersion.document_id,
                DocumentVersion.version_number,
            )
            .join(DocumentVersion)
            .where(tuple_(version, page).in_(include))
            .order_by(DocumentVersion.document_id, page)
        )
    ).all()
    return (
        [
            SourcePage(
                snap.tender_id,
                document_id,
                record.version_id,
                number,
                record.page_number,
                record.original_text,
                record.tables,
                record.warnings,
                record.method,
            )
            for record, document_id, number in rows
        ],
        available,
        omitted,
    )


def info(
    record: TenderAnalysis, *, stale: bool = False, include_result: bool = False
) -> AnalysisInfo:
    status: Stage = "stale" if stale else type_cast(Stage, record.status)
    duration = (
        (record.finished_at - record.started_at).total_seconds()
        if record.finished_at and record.started_at
        else None
    )
    return AnalysisInfo(
        id=record.id,
        status=status,
        provider=record.provider,
        model=record.model,
        created_at=record.created_at,
        finished_at=record.finished_at,
        error_code=record.error_code,
        source_versions=[UUID(ident) for ident in record.source_versions],
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
        cached_tokens=record.cached_tokens,
        requests=record.requests,
        estimated_cost=record.estimated_cost,
        duration_seconds=duration,
        reuse_count=record.reuse_count,
        result=AnalysisResult.model_validate(record.result)
        if record.result and include_result
        else None,
    )


async def overview(
    session: AsyncSession, snap: Snapshot, offset: int = 0, *, include_result: bool = True
) -> AnalysisOverview:
    history = list(
        await session.scalars(
            select(TenderAnalysis)
            .where(TenderAnalysis.tender_id == snap.tender_id)
            .order_by(TenderAnalysis.created_at.desc(), TenderAnalysis.id)
            .offset(offset)
            .limit(11)
        )
    )
    current = await session.scalar(
        select(TenderAnalysis).where(
            TenderAnalysis.tender_id == snap.tender_id, TenderAnalysis.fingerprint == snap.signature
        )
    )
    selected = current or (history[0] if offset == 0 and history else None)
    selected_info = (
        info(selected, stale=not current, include_result=include_result) if selected else None
    )
    return AnalysisOverview(
        status=selected_info.status
        if selected_info
        else ("blocked" if snap.reason else "not_requested"),
        reason=snap.reason,
        current=selected_info,
        has_more=len(history) > 10,
        history=[info(row, stale=row.fingerprint != snap.signature) for row in history[:10]],
    )


async def enqueue(
    session: AsyncSession, settings: Settings, tender_id: UUID, *, retry: bool = False
) -> TenderAnalysis:
    # A short per-tender row lock serializes duplicate clicks across processes.
    await session.execute(select(Tender.id).where(Tender.id == tender_id).with_for_update())
    snap = await snapshot(session, tender_id, settings)
    if snap.reason or snap.provider is None:
        raise AnalysisError(snap.reason or "provider_configuration_missing")
    record = await session.scalar(
        select(TenderAnalysis)
        .where(TenderAnalysis.tender_id == tender_id, TenderAnalysis.fingerprint == snap.signature)
        .with_for_update()
    )
    if record is not None:
        if record.status in {"completed", "partial"}:
            record.reuse_count += 1
        elif retry and record.status == "failed":
            if (
                record.requests >= settings.ai_max_requests
                or record.attempts >= 1 + settings.ai_max_retries
            ):
                raise AnalysisError("budget_exhausted")
            record.status, record.error_code, record.finished_at = "queued", None, None
        return record
    if retry:
        raise AnalysisError("no_failed_analysis")
    record = TenderAnalysis(
        tender_id=tender_id,
        fingerprint=snap.signature,
        provider=snap.provider.name,
        model=snap.provider.model,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        source_versions=[str(v) for v in snap.versions],
        warnings=snap.warnings,
    )
    session.add(record)
    await session.flush()
    return record


async def metrics(session: AsyncSession, settings: Settings) -> UsageMetrics:
    rows = (
        await session.execute(
            select(
                TenderAnalysis.tender_id,
                TenderAnalysis.fingerprint,
                TenderAnalysis.status,
            )
        )
    ).all()
    current = await snapshots(session, {tender_id for tender_id, _, _ in rows}, settings)
    stale = sum(
        status == "stale" or tender_id not in current or stored != current[tender_id].signature
        for tender_id, stored, status in rows
    )
    counts = (
        (
            await session.execute(
                select(
                    func.count().label("total"),
                    *(
                        func.count().filter(TenderAnalysis.status == status).label(status)
                        for status in ("queued", "processing", "completed", "partial", "failed")
                    ),
                    *(
                        func.coalesce(func.sum(getattr(TenderAnalysis, field)), 0).label(field)
                        for field in (
                            "reuse_count",
                            "input_tokens",
                            "output_tokens",
                            "cached_tokens",
                            "requests",
                            "citation_failures",
                        )
                    ),
                    func.sum(TenderAnalysis.estimated_cost).label("estimated_cost"),
                    func.avg(
                        func.extract(
                            "epoch", TenderAnalysis.finished_at - TenderAnalysis.started_at
                        )
                    ).label("average_seconds"),
                )
            )
        )
        .mappings()
        .one()
    )
    models = (
        await session.execute(
            select(TenderAnalysis.model, func.count()).group_by(TenderAnalysis.model)
        )
    ).all()
    return UsageMetrics(**counts, stale=stale, models={name: count for name, count in models})
