"""Audit and re-normalize stored GeM metadata without accessing the source."""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models.tender import Tender, TenderCategory, TenderRevision, TenderSource
from app.db.session import create_database_engine
from app.integrations.tenders.gem_connector import (
    END_FIELDS,
    GEM,
    REFERENCE,
    START_FIELDS,
    amount,
    field_missing,
    first_name,
    gem_id,
    normalize_gem,
    source_date,
    source_flag,
    text_value,
)
from app.integrations.tenders.gem_http import ProbeError
from app.integrations.tenders.source import NormalizedTender
from app.services.source_ingestion import content_hash, resolve_category

BATCH_SIZE = 100
CORRECTABLE = (
    "published_on",
    "starts_at",
    "closes_at",
    "ministry",
    "department",
    "quantity",
    "tender_type",
    "parent_reference",
    "parent_provider_id",
    "is_boq",
    "is_custom",
    "is_global",
    "is_high_value",
)
COVERAGE_COLUMNS = (
    *CORRECTABLE,
    "category_id",
    "external_id",
    "reference_number",
    "provider_external_id",
    "known_source_status",
)
METADATA_ONLY = (
    "b_bid_type",
    "b_status",
    "ra_b_status",
    "b_is_inactive",
    "ba_is_limited_tendering",
    "ba_is_single_packet",
    "bid_schedule",
    "parent_bid_schedule",
)


@dataclass
class FieldCoverage:
    column: str | None
    populated: int = 0
    missing: int = 0
    invalid: int = 0

    def observe(self, raw_value: object, valid: bool) -> None:
        if field_missing(raw_value):
            self.missing += 1
        elif valid:
            self.populated += 1
        else:
            self.invalid += 1


def source_columns() -> dict[str, str | None]:
    return {
        "id": "provider_external_id (fallback)",
        "b_id": "external_id, provider_external_id",
        "b_bid_number": "reference_number, tender_type",
        "b_category_name": "category_id",
        "bd_category_name": "category_id (fallback)",
        "b_total_quantity": "quantity",
        "ba_official_details_minName": "ministry",
        "b_ministry_name": "ministry (fallback)",
        "ba_official_details_deptName": "department",
        "b_department_name": "department (fallback)",
        "b_organization_name": "organization",
        "b_id_parent": "parent_provider_id",
        "bd_details_is_boq": "is_boq",
        "b_is_custom_item": "is_custom",
        "ba_is_global_tendering": "is_global",
        "is_high_value": "is_high_value",
        "b_bid_number_parent": "parent_reference",
        "parent_bid_number": "parent_reference (fallback)",
        **dict.fromkeys(START_FIELDS, "starts_at, published_on"),
        **dict.fromkeys(END_FIELDS, "closes_at"),
        **dict.fromkeys(METADATA_ONLY),
    }


def valid_source_field(key: str, value: object) -> bool:
    if key in {"bd_details_is_boq", "b_is_custom_item", "ba_is_global_tendering", "is_high_value"}:
        return source_flag(value) is not None
    if key in {"id", "b_id", "b_id_parent"}:
        return gem_id(value) is not None
    if key in {"b_bid_number", "b_bid_number_parent", "parent_bid_number"}:
        return REFERENCE.fullmatch(text_value(value, limit=180) or "") is not None
    if key in START_FIELDS or key in END_FIELDS:
        return source_date({key: value}, (key,)).day is not None
    if key == "b_total_quantity":
        return amount(value, 3) is not None
    if key in {"b_category_name", "bd_category_name"}:
        return first_name({key: value}, key, limit=180) is not None
    if key in {"bid_schedule", "parent_bid_schedule"}:
        return isinstance(value, list) and all(isinstance(item, dict) for item in value)
    if key in METADATA_ONLY:
        item = value[0] if isinstance(value, list) and len(value) == 1 else value
        # Numeric status/type/flag fields are checked only for shape.
        return gem_id(item) is not None
    if key in source_columns():
        return first_name({key: value}, key, limit=240) is not None
    return True


@dataclass
class BackfillReport:
    applied: bool
    gem_rows: int = 0
    raw_rows: int = 0
    public_rows: int = 0
    visible_rows_excluded: int = 0
    changed: int = 0
    unchanged: int = 0
    invalid_records: int = 0
    identity_conflicts: int = 0
    duplicate_external_ids: int = 0
    duplicate_provider_ids: int = 0
    duplicate_references: int = 0
    parents: Counter[str] = field(default_factory=Counter)
    before: Counter[str] = field(
        default_factory=lambda: Counter(dict.fromkeys(COVERAGE_COLUMNS, 0))
    )
    after: Counter[str] = field(default_factory=lambda: Counter(dict.fromkeys(COVERAGE_COLUMNS, 0)))
    source_fields: dict[str, FieldCoverage] = field(
        default_factory=lambda: {
            key: FieldCoverage(column) for key, column in source_columns().items()
        }
    )

    def observe_source(self, raw: Mapping[str, object]) -> None:
        for key in raw:
            # Include other observed source fields without echoing arbitrary key content.
            if re.fullmatch(r"(?:b_|ba_|bd_|ra_b_|is_)[a-zA-Z0-9_]{1,60}", key):
                self.source_fields.setdefault(key, FieldCoverage(None, missing=self.raw_rows - 1))
        for key, coverage in self.source_fields.items():
            value = raw.get(key)
            coverage.observe(value, valid_source_field(key, value))


@dataclass
class LocalIdentities:
    external_ids: Counter[str]
    provider_ids: Counter[str]
    references: Counter[str]
    reference_by_id: dict[str, str]
    references_with_id: set[str]

    def parent_issue(self, row: Tender, raw: Mapping[str, object]) -> str:
        primary = text_value(raw.get("b_bid_number_parent"), limit=180)
        fallback = text_value(raw.get("parent_bid_number"), limit=180)
        parent = primary or fallback
        raw_parent_id = raw.get("b_id_parent")
        parent_id = gem_id(raw_parent_id)
        current_id = row.provider_external_id or row.external_id
        if not parent and all(
            field_missing(raw.get(key))
            for key in ("b_bid_number_parent", "parent_bid_number", "b_id_parent")
        ):
            return "no_parent"
        if parent == row.reference_number or parent_id == current_id:
            return "self_reference"
        if primary and fallback and REFERENCE.fullmatch(primary) and REFERENCE.fullmatch(fallback):
            if primary != fallback:
                return "conflicting_references"
        if not field_missing(raw_parent_id) and parent_id is None:
            return "invalid_parent_id"
        match = REFERENCE.fullmatch(parent or "")
        if parent is None or not match or ("/R/" in row.reference_number and match[1] != "B"):
            return "invalid_reference"
        if (parent_id and self.provider_ids[parent_id] > 1) or self.references[parent] > 1:
            return "ambiguous"
        stored_ref = self.reference_by_id.get(parent_id) if parent_id else None
        if stored_ref is not None and stored_ref != parent:
            return "id_reference_conflict"
        if parent_id and stored_ref is None and parent in self.references_with_id:
            return "id_reference_conflict"
        if self.references[parent]:
            return "resolved" if stored_ref is not None else "reference_only"
        return "not_in_local_catalog"


def duplicate_count(counts: Counter[str]) -> int:
    return sum(n - 1 for n in counts.values() if n > 1)


async def local_identities(session: AsyncSession) -> LocalIdentities:
    identities = LocalIdentities(Counter(), Counter(), Counter(), {}, set())
    rows = await session.execute(
        select(Tender.external_id, Tender.provider_external_id, Tender.reference_number).where(
            Tender.source_key == GEM.code
        )
    )
    for external, provider, reference in rows:
        identities.external_ids[external] += 1
        if provider:
            identities.provider_ids[provider] += 1
        identities.references[reference] += 1
        if source_id := gem_id(provider or external):
            identities.reference_by_id[source_id] = reference
            identities.references_with_id.add(reference)
    return identities


def populated(report: Counter[str], values: Mapping[str, object]) -> None:
    report.update(key for key, value in values.items() if value is not None)


async def apply_fields(
    session: AsyncSession,
    row: Tender,
    record: NormalizedTender,
    changes: Mapping[str, object],
) -> None:
    # Only private normalization columns are writable. Keep publication, source and raw data intact.
    for key in CORRECTABLE:
        if key in changes:
            setattr(row, key, changes[key])
    if "category_id" in changes:
        row.category_id = await resolve_category(session, record.category)
    fingerprint = content_hash(
        record.model_copy(
            update={
                "parent_reference": row.parent_reference,
                "parent_provider_id": row.parent_provider_id,
            }
        )
    )
    if row.connector_fingerprint and row.connector_fingerprint != fingerprint:
        session.add(
            TenderRevision(
                tender_id=row.id,
                fingerprint=fingerprint,
                previous_fingerprint=row.connector_fingerprint,
            )
        )
    row.connector_fingerprint = row.fingerprint = fingerprint
    row.updated_at = datetime.now(UTC)


async def process_row(
    session: AsyncSession,
    report: BackfillReport,
    identities: LocalIdentities,
    row: Tender,
    category: str | None,
) -> None:
    report.gem_rows += 1
    report.public_rows += int(row.catalog_visible)
    if not row.raw_metadata:
        return
    report.raw_rows += 1
    raw = row.raw_metadata
    report.observe_source(raw)
    before = {name: getattr(row, name) for name in CORRECTABLE}
    before.update(
        {
            "category_id": category,
            "external_id": row.external_id,
            "reference_number": row.reference_number,
            "provider_external_id": row.provider_external_id,
            "known_source_status": row.source_status if row.source_status != "unknown" else None,
        }
    )
    populated(report.before, before)
    parent_issue = identities.parent_issue(row, raw)
    report.parents[parent_issue] += 1
    after = before.copy()
    if row.catalog_visible:
        report.visible_rows_excluded += 1
    else:
        try:
            record = normalize_gem(raw)
        except (ProbeError, ValidationError, ValueError, OverflowError):
            report.invalid_records += 1
        else:
            if record.reference_number != row.reference_number or record.external_id != (
                row.provider_external_id or row.external_id
            ):
                report.identity_conflicts += 1
            else:
                updates = {name: getattr(record, name) for name in CORRECTABLE}
                if parent_issue in {
                    "self_reference",
                    "invalid_reference",
                    "id_reference_conflict",
                    "ambiguous",
                    "conflicting_references",
                    "invalid_parent_id",
                }:
                    # Retain existing values for review. Do not write a known conflicting link.
                    updates["parent_reference"] = None
                    updates["parent_provider_id"] = None
                updates["category_id"] = record.category
                changes = {
                    key: val
                    for key, val in updates.items()
                    if val is not None and val != before[key]
                }
                after.update(changes)
                if changes:
                    if report.applied:
                        await apply_fields(session, row, record, changes)
                    report.changed += 1
                else:
                    report.unchanged += 1
    populated(report.after, after)


async def audit_gem_backfill(settings: Settings, *, apply: bool = False) -> BackfillReport:
    report = BackfillReport(applied=apply)
    engine = create_database_engine(settings)
    try:
        async with async_sessionmaker(engine).begin() as session:
            if apply:
                # Existing connector and snapshot writes use the same GeM source lock.
                await session.get(TenderSource, GEM.code, with_for_update=True)
            else:
                await session.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
            identities = await local_identities(session)
            report.duplicate_external_ids = duplicate_count(identities.external_ids)
            report.duplicate_provider_ids = duplicate_count(identities.provider_ids)
            report.duplicate_references = duplicate_count(identities.references)
            base_query = (
                select(Tender, TenderCategory.name)
                .outerjoin(TenderCategory, TenderCategory.id == Tender.category_id)
                .where(Tender.source_key == GEM.code)
                .order_by(Tender.id)
                .limit(BATCH_SIZE)
            )
            cursor: UUID | None = None
            while True:
                query = base_query.where(Tender.id > cursor) if cursor is not None else base_query
                rows = (await session.execute(query)).all()
                if not rows:
                    break
                for row, category in rows:
                    await process_row(session, report, identities, row, category)
                cursor = rows[-1][0].id
    finally:
        await engine.dispose()
    return report
