from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.accounts.profile import ProfileData, profile_view
from app.ai.repository import digest
from app.db.models.account import BusinessProfile
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender
from app.eligibility.engine import VERSION, assess
from app.eligibility.private_review import Contents, latest
from app.eligibility.repository import get_profile, opportunity, source_fingerprint, today
from app.eligibility.rules import Citation, Result, RuleSet
from app.repositories.tenders import IST


class Coverage(BaseModel):
    identified: int
    verified: int
    pending: int
    rejected: int
    complete: bool
    conflicts: int


class Snapshot(BaseModel):
    coverage: Coverage
    result: Result
    first_time_bidder: bool


class Assessment(BaseModel):
    id: UUID
    created_at: datetime
    profile_version: int
    review_revision: int
    stale: bool
    snapshot: Snapshot


def coverage(contents: Contents) -> Coverage:
    verified = sum(item.state == "verified" and item.rule is not None for item in contents.items)
    rejected = sum(item.state == "rejected" for item in contents.items)
    return Coverage(
        identified=len(contents.items),
        verified=verified,
        rejected=rejected,
        pending=len(contents.items) - verified - rejected,
        complete=contents.complete,
        conflicts=sum(item.state == "conflicting" for item in contents.items),
    )


def assess_snapshot(contents: Contents, profile: ProfileData, tender: Tender) -> Snapshot | None:
    scope = coverage(contents)
    verified = [item.rule for item in contents.items if item.state == "verified" and item.rule]
    if not verified:
        return None
    result = assess(
        RuleSet(rules=verified, complete=scope.complete and not scope.pending),
        profile,
        today(),
        tender.closes_at.astimezone(IST).date() if tender.closes_at else None,
        require_readiness=True,
    )
    if scope.conflicts:
        if result.overall == "potentially_eligible":
            result.overall = "manual_review_required"
        result.explanation = "The reviewed source includes unresolved conflicting requirements."
    elif not scope.complete:
        result.explanation = (
            "Document or requirement coverage is incomplete. Verify remaining clauses."
        )
    return Snapshot(
        coverage=scope,
        result=result,
        first_time_bidder=(
            profile.business.registration_stage in ("planning", "not_registered")
            or profile.business.business_type == "individual"
        ),
    )


def signature(profile: BusinessProfile, review: RequirementRevision, tender: Tender) -> str:
    return digest(
        (
            profile.id,
            profile.version,
            review.id,
            review.source_fingerprint,
            today(),
            opportunity(tender),
            VERSION,
        )
    )


async def persist(
    session: AsyncSession,
    profile: BusinessProfile,
    review: RequirementRevision,
    tender: Tender,
) -> LocalAssessment | None:
    key = signature(profile, review, tender)
    row = await session.scalar(
        select(LocalAssessment).where(
            LocalAssessment.profile_id == profile.id,
            LocalAssessment.fingerprint == key,
        )
    )
    if row:
        return row
    snapshot = assess_snapshot(
        Contents.model_validate(review.contents), ProfileData.model_validate(profile.data), tender
    )
    if snapshot is None:
        return None
    row = LocalAssessment(
        profile_id=profile.id,
        tender_id=tender.id,
        review_id=review.id,
        profile_version=profile.version,
        rules_version=VERSION,
        fingerprint=key,
        result=snapshot.model_dump(mode="json"),
    )
    session.add(row)
    await session.flush()
    return row


def view(
    row: LocalAssessment,
    revision: int,
    tender: Tender,
    profile: BusinessProfile,
    current: RequirementRevision | None,
) -> Assessment:
    return Assessment(
        id=row.id,
        created_at=row.created_at,
        profile_version=row.profile_version,
        review_revision=revision,
        stale=current is None or row.fingerprint != signature(profile, current, tender),
        snapshot=Snapshot.model_validate(row.result),
    )


async def owned_assessments(
    session: AsyncSession,
    profile: BusinessProfile,
    tender: UUID,
    target: UUID | None = None,
    *,
    offset: int = 0,
    limit: int = 20,
) -> list[tuple[LocalAssessment, int]]:
    query = (
        select(LocalAssessment, RequirementRevision.revision)
        .join(RequirementRevision, RequirementRevision.id == LocalAssessment.review_id)
        .where(LocalAssessment.profile_id == profile.id, LocalAssessment.tender_id == tender)
    )
    if target:
        query = query.where(LocalAssessment.id == target)
    return [
        (row, revision)
        for row, revision in (
            await session.execute(
                query.order_by(LocalAssessment.created_at.desc(), LocalAssessment.id.desc())
                .offset(offset)
                .limit(limit)
            )
        ).all()
    ]


def profile_summary(profile: BusinessProfile) -> dict[str, str | int | None]:
    data = ProfileData.model_validate(profile.data)
    summary = profile_view(data, profile.id, profile.version, profile.updated_at)
    return {
        "name": data.business.name,
        "structure": data.business.business_type,
        "version": profile.version,
        "completed_sections": len(summary.complete_sections),
        "available_sections": summary.available_sections,
    }


class AssessmentExplanation(BaseModel):
    status: str
    stale: bool
    complete: bool
    actions: list[str]
    citations: list[Citation]


@dataclass(frozen=True)
class AccountAssessmentContext:
    sessions: async_sessionmaker[AsyncSession]
    user: UUID
    tender: UUID

    async def profile(self) -> dict[str, str | int | None]:
        async with self.sessions() as session:
            profile = await get_profile(session, self.user)
            if profile is None:
                return {}
            summary = profile_summary(profile)
            summary.pop("name", None)
            return summary

    async def current(
        self, session: AsyncSession
    ) -> tuple[Tender | None, RequirementRevision | None]:
        tender = await session.get(Tender, self.tender)
        revision = await latest(session, self.tender)
        if (
            tender is None
            or revision is None
            or revision.stage != "reviewed"
            or revision.source_fingerprint != await source_fingerprint(session, tender)
        ):
            return tender, None
        return tender, revision

    async def requirements(self) -> list[str]:
        async with self.sessions() as session:
            _, current = await self.current(session)
            if not current:
                return []
            return [
                item.title
                for item in Contents.model_validate(current.contents).items
                if item.state == "verified"
            ][:12]

    async def explanation(self, *, recalculate: bool = False) -> AssessmentExplanation | None:
        async with self.sessions() as session:
            profile = await get_profile(session, self.user)
            if profile is None:
                return None
            tender, current = await self.current(session)
            if tender is None or not opportunity(tender):
                return None
            stale = False
            if recalculate and current:
                snapshot = assess_snapshot(
                    Contents.model_validate(current.contents),
                    ProfileData.model_validate(profile.data),
                    tender,
                )
            else:
                history = await owned_assessments(session, profile, self.tender, limit=1)
                if not history:
                    return None
                row, _ = history[0]
                stale = current is None or row.fingerprint != signature(profile, current, tender)
                snapshot = Snapshot.model_validate(row.result)
        if snapshot is None:
            return None
        if stale:
            return AssessmentExplanation(
                status="stale",
                stale=True,
                complete=False,
                actions=["Run the assessment again using the current profile and requirements."],
                citations=[],
            )
        issues = [
            item
            for item in snapshot.result.findings
            if item.status not in {"satisfied", "not_applicable"}
        ][:5]
        return AssessmentExplanation(
            status=snapshot.result.overall,
            stale=False,
            complete=snapshot.coverage.complete,
            actions=[
                f"{item.title} · {item.status.replace('_', ' ')} · {item.next_action}"
                for item in issues
            ],
            citations=[source for item in issues for source in item.evidence][:8],
        )
