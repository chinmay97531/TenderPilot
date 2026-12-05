"""Ownership, current-source checks, and transactional plan persistence."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.profile import ProfileData
from app.db.models.account import BusinessProfile
from app.db.models.preparation import PreparationHistory, PreparationWorkspace
from app.db.models.requirements import LocalAssessment, RequirementRevision
from app.db.models.tender import Tender
from app.eligibility.local_assessment import Snapshot, signature
from app.eligibility.private_review import Contents, latest, tender_for
from app.eligibility.repository import get_profile, source_fingerprint
from app.preparation.engine import (
    evaluate_tasks,
    financial_summary,
    make_plan,
    readiness,
    reconcile,
)
from app.preparation.schemas import (
    CustomTask,
    DocumentUpdate,
    Estimate,
    Milestone,
    Plan,
    Reminder,
    Task,
    TaskUpdate,
    WorkspaceAction,
    WorkspaceView,
)
from app.preparation.spec import validate_dependencies

Change = TaskUpdate | CustomTask | DocumentUpdate | Reminder | Estimate | WorkspaceAction


@dataclass(frozen=True)
class Current:
    tender: Tender
    review: RequirementRevision | None
    assessment: LocalAssessment | None


async def current(session: AsyncSession, tender: Tender, profile: BusinessProfile) -> Current:
    review = await latest(session, tender.id)
    if not review or review.stage != "reviewed":
        return Current(tender, None, None)
    if review.source_fingerprint != await source_fingerprint(session, tender):
        return Current(tender, None, None)
    assessment = await session.scalar(
        select(LocalAssessment).where(
            LocalAssessment.profile_id == profile.id,
            LocalAssessment.tender_id == tender.id,
            LocalAssessment.review_id == review.id,
            LocalAssessment.fingerprint == signature(profile, review, tender),
        )
    )
    return Current(tender, review, assessment)


async def owned_profile(
    session: AsyncSession, user: UUID, *, write: bool = False
) -> BusinessProfile:
    profile = await get_profile(session, user, lock=write)
    if not profile:
        raise HTTPException(404, "Set up a business profile first")
    return profile


async def owned(
    session: AsyncSession,
    profile: BusinessProfile,
    tender: UUID,
    workspace: UUID,
    *,
    write: bool = False,
) -> PreparationWorkspace:
    query = select(PreparationWorkspace).where(
        PreparationWorkspace.profile_id == profile.id,
        PreparationWorkspace.tender_id == tender,
        PreparationWorkspace.id == workspace,
    )
    if write:
        query = query.with_for_update()
    row = await session.scalar(query)
    if not row:
        raise HTTPException(404, "Preparation workspace unavailable")
    return row


def generate(profile: BusinessProfile, state: Current) -> Plan:
    if not state.review or not state.assessment:
        raise HTTPException(
            409, "Run eligibility assessment against the current reviewed tender first"
        )
    return make_plan(
        Contents.model_validate(state.review.contents),
        Snapshot.model_validate(state.assessment.result),
        ProfileData.model_validate(profile.data),
        state.review.revision,
        state.assessment.created_at,
        title=state.tender.title,
        reference=state.tender.reference_number,
        deadline=state.tender.closes_at,
    )


async def create(
    session: AsyncSession,
    user: UUID,
    tender_id: UUID,
) -> tuple[PreparationWorkspace, Current, bool]:
    profile = await owned_profile(session, user, write=True)
    tender = await tender_for(session, tender_id)
    state = await current(session, tender, profile)
    existing = await session.scalar(
        select(PreparationWorkspace).where(
            PreparationWorkspace.profile_id == profile.id,
            PreparationWorkspace.tender_id == tender_id,
            PreparationWorkspace.archived_at.is_(None),
        )
    )
    if existing:
        return existing, state, False
    if tender.closes_at and tender.closes_at <= datetime.now(UTC):
        raise HTTPException(409, "The official tender deadline has passed")
    plan = generate(profile, state)
    assert state.assessment is not None and state.review is not None
    row = PreparationWorkspace(
        profile_id=profile.id,
        tender_id=tender_id,
        assessment_id=state.assessment.id,
        review_id=state.review.id,
        plan=plan.model_dump(mode="json"),
    )
    session.add(row)
    await session.flush()
    return row, state, True


async def summarize(
    session: AsyncSession,
    row: PreparationWorkspace,
    state: Current,
    *,
    now: datetime | None = None,
) -> WorkspaceView:
    now = now or datetime.now(UTC)
    plan = Plan.model_validate(row.plan)
    current_deadline = state.tender.closes_at
    stale = state.assessment is None or state.assessment.id != row.assessment_id
    tasks = evaluate_tasks(plan, now)
    review = await session.get(RequirementRevision, row.review_id)
    assert review is not None
    return WorkspaceView(
        id=row.id,
        tender_id=row.tender_id,
        version=row.version,
        revision=review.revision,
        assessment_id=row.assessment_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        archived_at=row.archived_at,
        stale=stale,
        current_deadline=current_deadline,
        evaluated_at=now,
        plan=plan,
        tasks=tasks,
        finance=financial_summary(plan),
        readiness=readiness(
            plan,
            tasks,
            now,
            stale=stale,
            archived=row.archived_at is not None,
            current_deadline=current_deadline,
        ),
    )


def check_prerequisites(plan: Plan, task_id: str, dependencies: list[str]) -> None:
    active = {task.id for task in plan.tasks if task.change != "superseded"}
    if not set(dependencies).issubset(active) or len(set(dependencies)) != len(dependencies):
        raise HTTPException(422, "Choose distinct current prerequisites")
    graph = {
        task.id: [dependency for dependency in task.dependencies if dependency in active]
        for task in plan.tasks
        if task.id in active
    }
    graph[task_id] = dependencies
    try:
        validate_dependencies(graph)
    except ValueError:
        raise HTTPException(422, "Prerequisites cannot form a cycle") from None


def change_plan(plan: Plan, change: Change, *, now: datetime) -> None:
    if isinstance(change, TaskUpdate):
        task = next(
            (
                task
                for task in plan.tasks
                if task.id == change.task_id and task.change != "superseded"
            ),
            None,
        )
        if not task:
            raise HTTPException(404, "Task unavailable")
        if change.dependencies is not None:
            if task.requirement_id:
                raise HTTPException(422, "Reviewed prerequisites belong to the tender revision")
            check_prerequisites(plan, task.id, change.dependencies)
            task.dependencies = change.dependencies
        task.state, task.notes = change.status, change.notes
    elif isinstance(change, CustomTask):
        if sum(task.requirement_id is None for task in plan.tasks) >= 30:
            raise HTTPException(409, "Custom task limit reached")
        new = Task(
            id="custom-" + uuid4().hex,
            title=change.title,
            description=change.description,
            category=change.category,
            classification="optional",
            next_action="Review your preparation note.",
            dependencies=change.dependencies,
        )
        check_prerequisites(plan, new.id, new.dependencies)
        plan.tasks.append(new)
    elif isinstance(change, DocumentUpdate):
        document = next((item for item in plan.documents if item.id == change.document_id), None)
        if not document:
            raise HTTPException(404, "Document register entry unavailable")
        if change.self_checked and (
            change.availability != "available" or change.status != "prepared"
        ):
            raise HTTPException(422, "A self-check requires available, prepared evidence")
        document.availability, document.status = change.availability, change.status
        document.expiry, document.notes, document.self_checked = (
            change.expiry,
            change.notes,
            change.self_checked,
        )
    elif isinstance(change, Reminder):
        if sum(not item.official for item in plan.milestones) >= 30:
            raise HTTPException(409, "Reminder limit reached")
        if change.at <= now:
            raise HTTPException(422, "Choose a future reminder time")
        plan.milestones.append(
            Milestone(
                id="reminder-" + uuid4().hex,
                title=change.title,
                at=change.at,
                kind="reminder",
                official=False,
            )
        )
    elif isinstance(change, Estimate):
        plan.working_capital_inr = change.working_capital_inr
        plan.estimate_overridden = True


async def update(
    session: AsyncSession, user: UUID, tender_id: UUID, workspace_id: UUID, change: Change
) -> WorkspaceView:
    profile = await owned_profile(session, user, write=True)
    row = await owned(session, profile, tender_id, workspace_id, write=True)
    if row.version != change.version or row.archived_at is not None:
        raise HTTPException(409, "Refresh this workspace before making changes")
    tender = await tender_for(session, tender_id)
    state = await current(session, tender, profile)
    plan = Plan.model_validate(row.plan)
    now = datetime.now(UTC)
    if isinstance(change, WorkspaceAction):
        if change.operation == "archive":
            row.archived_at = now
        elif state.assessment and state.assessment.id == row.assessment_id:
            return await summarize(session, row, state)
        else:
            new_plan = generate(profile, state)
            assert state.assessment is not None and state.review is not None
            session.add(
                PreparationHistory(
                    workspace_id=row.id,
                    version=row.version,
                    review_id=row.review_id,
                    assessment_id=row.assessment_id,
                    plan=row.plan,
                )
            )
            plan = reconcile(plan, new_plan)
            row.assessment_id, row.review_id = state.assessment.id, state.review.id
    else:
        change_plan(plan, change, now=now)
    row.version += 1
    row.updated_at = now
    row.plan = plan.model_dump(mode="json")
    await session.flush()
    return await summarize(session, row, state, now=now)


async def active_view(session: AsyncSession, user: UUID, tender_id: UUID) -> WorkspaceView | None:
    profile = await get_profile(session, user)
    if not profile:
        return None
    tender = await tender_for(session, tender_id)
    row = await session.scalar(
        select(PreparationWorkspace).where(
            PreparationWorkspace.profile_id == profile.id,
            PreparationWorkspace.tender_id == tender_id,
            PreparationWorkspace.archived_at.is_(None),
        )
    )
    if row:
        return await summarize(session, row, await current(session, tender, profile))
    return None
