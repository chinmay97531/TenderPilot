"""Public evidence releases and owner-scoped assessments."""

from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.profile import ProfileData
from app.accounts.security import reject
from app.ai.intelligence import clean
from app.ai.repository import digest, snapshot
from app.ai.schemas import AnalysisResult
from app.core.config import Settings
from app.db.models.account import (
    BusinessProfile,
    ChecklistProgress,
    EligibilityAssessment,
    EligibilityRelease,
)
from app.db.models.analysis import TenderAnalysis
from app.db.models.document import DocumentVersion
from app.db.models.tender import Tender, TenderCorrigendum, TenderDocument
from app.eligibility.engine import VERSION, assess
from app.eligibility.rules import ChecklistUpdate, Result, RuleSet
from app.repositories.tenders import IST


def today() -> date:
    return datetime.now(IST).date()


def public_https(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


async def public_tender(session: AsyncSession, ident: UUID) -> Tender:
    tender = await session.scalar(
        select(Tender).where(
            Tender.id == ident,
            Tender.catalog_visible.is_(True),
        )
    )
    if tender is None:
        raise reject(404)
    return tender


def opportunity(tender: Tender) -> bool:
    if tender.source_status in {"closed", "cancelled"} or tender.tender_type == "reverse_auction":
        return False
    if tender.source_key == "gem" and "/B/" not in tender.reference_number:
        return False
    return bool(tender.closes_at and tender.closes_at > datetime.now(UTC))


async def source_fingerprints(session: AsyncSession, tenders: list[Tender]) -> dict[UUID, str]:
    if not tenders:
        return {}
    identifiers = [tender.id for tender in tenders]
    version_rows = (
        await session.execute(
            select(
                TenderDocument.tender_id,
                TenderDocument.id,
                TenderDocument.url,
                TenderDocument.processing_status,
                DocumentVersion.id,
                DocumentVersion.sha256,
                DocumentVersion.finished_at,
                DocumentVersion.status,
            )
            .outerjoin(DocumentVersion)
            .where(TenderDocument.tender_id.in_(identifiers))
            .order_by(TenderDocument.id, DocumentVersion.version_number)
        )
    ).all()
    amendment_rows = (
        await session.execute(
            select(
                TenderCorrigendum.tender_id,
                TenderCorrigendum.id,
                TenderCorrigendum.url,
                TenderCorrigendum.published_on,
            )
            .where(TenderCorrigendum.tender_id.in_(identifiers))
            .order_by(TenderCorrigendum.id)
        )
    ).all()
    analysis_rows = (
        await session.execute(
            select(
                TenderAnalysis.tender_id,
                TenderAnalysis.id,
                TenderAnalysis.fingerprint,
                TenderAnalysis.status,
                TenderAnalysis.finished_at,
            )
            .where(TenderAnalysis.tender_id.in_(identifiers))
            .order_by(TenderAnalysis.id)
        )
    ).all()
    versions: dict[UUID, list[list[Any]]] = defaultdict(list)
    amendments: dict[UUID, list[list[Any]]] = defaultdict(list)
    analyses: dict[UUID, list[list[Any]]] = defaultdict(list)
    for ident, *row in version_rows:
        versions[ident].append(row)
    for ident, *row in amendment_rows:
        amendments[ident].append(row)
    for ident, *row in analysis_rows:
        analyses[ident].append(row)
    return {
        tender.id: digest(
            (
                tender.title,
                tender.reference_number,
                tender.closes_at,
                tender.catalog_visible,
                tender.tender_type,
                tender.source_status,
                tender.estimated_value,
                tender.emd,
                versions[tender.id],
                amendments[tender.id],
                analyses[tender.id],
            )
        )
        for tender in tenders
    }


async def source_fingerprint(session: AsyncSession, tender: Tender) -> str:
    return (await source_fingerprints(session, [tender]))[tender.id]


async def current_releases(
    session: AsyncSession, tenders: list[Tender]
) -> dict[UUID, EligibilityRelease]:
    if not tenders:
        return {}
    by_id = {tender.id: tender for tender in tenders if tender.catalog_visible}
    recent = (
        await session.scalars(
            select(EligibilityRelease)
            .where(EligibilityRelease.tender_id.in_(by_id))
            .distinct(EligibilityRelease.tender_id)
            .order_by(EligibilityRelease.tender_id, EligibilityRelease.revision.desc())
        )
    ).all()
    signatures = await source_fingerprints(session, [by_id[row.tender_id] for row in recent])
    return {
        row.tender_id: row for row in recent if signatures[row.tender_id] == row.source_fingerprint
    }


async def current_release(session: AsyncSession, tender: Tender) -> EligibilityRelease | None:
    return (await current_releases(session, [tender])).get(tender.id)


async def release_review(
    session: AsyncSession,
    settings: Settings,
    tender_id: UUID,
    analysis_id: UUID,
    review: RuleSet,
) -> EligibilityRelease:
    """Trusted operator only. Verify all published excerpts against the private analysis result."""
    await session.execute(select(Tender.id).where(Tender.id == tender_id).with_for_update())
    tender = await public_tender(session, tender_id)
    latest = await session.scalar(
        select(TenderAnalysis)
        .where(
            TenderAnalysis.tender_id == tender.id,
            TenderAnalysis.status == "completed",
        )
        .order_by(TenderAnalysis.created_at.desc())
        .limit(1)
    )
    if latest is None or latest.id != analysis_id or not latest.result:
        raise reject(409)
    if latest.fingerprint != (await snapshot(session, tender.id, settings)).signature:
        raise reject(409)
    documents = {
        row.id: row
        for row in await session.scalars(
            select(TenderDocument).where(
                TenderDocument.tender_id == tender.id,
                TenderDocument.processing_status == "linked",
            )
        )
    }
    result = AnalysisResult.model_validate(latest.result)
    allowed = {
        (documents[item.document_id].url, item.page, clean(item.quote))
        for finding in result.findings
        for item in finding.citations
        if item.tender_id == tender.id
        and item.document_id in documents
        and public_https(documents[item.document_id].url)
    }
    if any(
        (citation.url, citation.page, clean(citation.quote)) not in allowed
        for rule in review.rules
        for citation in [*rule.evidence, *rule.exemption_evidence]
    ):
        raise reject(422)
    previous = await session.scalar(
        select(EligibilityRelease)
        .where(
            EligibilityRelease.tender_id == tender.id,
        )
        .order_by(EligibilityRelease.revision.desc())
        .limit(1)
    )
    record = EligibilityRelease(
        tender_id=tender.id,
        analysis_id=latest.id,
        revision=previous.revision + 1 if previous else 1,
        source_fingerprint=await source_fingerprint(session, tender),
        evidence=review.model_dump(mode="json"),
    )
    session.add(record)
    await session.flush()
    return record


def fingerprint(profile: BusinessProfile, release: EligibilityRelease, tender: Tender) -> str:
    # Date-based checks can become stale even when no row was changed.
    return digest(
        (
            profile.id,
            profile.version,
            release.id,
            release.source_fingerprint,
            VERSION,
            today(),
            opportunity(tender),
        )
    )


async def get_profile(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> BusinessProfile | None:
    query = select(BusinessProfile).where(BusinessProfile.user_id == user_id)
    return (await session.scalars(query.with_for_update() if lock else query)).one_or_none()


async def create_assessment(
    session: AsyncSession,
    user_id: UUID,
    tender_id: UUID,
) -> tuple[EligibilityAssessment, Tender, EligibilityRelease, BusinessProfile]:
    tender = await public_tender(session, tender_id)
    profile = await get_profile(session, user_id, lock=True)
    release = await current_release(session, tender)
    if profile is None or release is None or not opportunity(tender):
        raise reject(409)
    key = fingerprint(profile, release, tender)
    row = await session.scalar(
        select(EligibilityAssessment).where(
            EligibilityAssessment.profile_id == profile.id,
            EligibilityAssessment.tender_id == tender.id,
            EligibilityAssessment.fingerprint == key,
        )
    )
    if row is None:
        deadline = tender.closes_at.astimezone(IST).date() if tender.closes_at else None
        result = assess(
            RuleSet.model_validate(release.evidence),
            ProfileData.model_validate(profile.data),
            today(),
            deadline,
        )
        row = EligibilityAssessment(
            profile_id=profile.id,
            tender_id=tender.id,
            release_id=release.id,
            profile_version=profile.version,
            rules_version=VERSION,
            fingerprint=key,
            result=result.model_dump(mode="json"),
        )
        session.add(row)
        await session.flush()
    return row, tender, release, profile


async def with_checklist(session: AsyncSession, row: EligibilityAssessment) -> Result:
    result = Result.model_validate(row.result)
    progress = {
        item.item_id: item
        for item in await session.scalars(
            select(ChecklistProgress).where(
                ChecklistProgress.assessment_id == row.id,
            )
        )
    }
    for item in result.checklist:
        if item.id in progress:
            stored = ChecklistUpdate.model_validate(progress[item.id], from_attributes=True)
            item.status, item.notes = stored.status, stored.notes
    status_by_rule: dict[str, list[str]] = defaultdict(list)
    for item in result.checklist:
        status_by_rule[item.requirement_id].append(item.status)
    for step in result.roadmap:
        related = status_by_rule.get(step.requirement_id, []) if step.requirement_id else []
        if related and all(status in {"available", "not_applicable"} for status in related):
            step.completion = "available"
        elif "needs_verification" in related:
            step.completion = "needs_verification"
        elif any(status != "not_started" for status in related):
            step.completion = "in_progress"
    return result


async def assessment_view(
    session: AsyncSession,
    row: EligibilityAssessment,
    release: EligibilityRelease,
    tender: Tender,
    profile: BusinessProfile,
) -> dict[str, Any]:
    return {
        "id": row.id,
        "profile_version": row.profile_version,
        "release_revision": release.revision,
        "created_at": row.created_at,
        "stale": row.fingerprint != fingerprint(profile, release, tender),
        "result": await with_checklist(session, row),
    }


async def recent_assessment(
    session: AsyncSession,
    profile_id: UUID,
    tender_id: UUID,
    release_id: UUID,
    target: UUID | None = None,
) -> EligibilityAssessment | None:
    query = select(EligibilityAssessment).where(
        EligibilityAssessment.profile_id == profile_id,
        EligibilityAssessment.tender_id == tender_id,
        EligibilityAssessment.release_id == release_id,
    )
    if target is not None:
        query = query.where(EligibilityAssessment.id == target)
    return (
        await session.scalars(query.order_by(EligibilityAssessment.created_at.desc()).limit(1))
    ).one_or_none()
