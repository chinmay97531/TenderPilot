"""Read-only preparation explanations for the account's tender conversation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.assistant.schemas import Answer
from app.eligibility.rules import Citation
from app.preparation.service import active_view
from app.repositories.tenders import IST

Section = Literal["overview", "tasks", "documents", "finance", "deadlines", "changes"]
KEYWORDS: dict[Section, tuple[str, ...]] = {
    "overview": ("preparation workspace", "bid preparation", "readiness"),
    "tasks": (
        "prepare first",
        "checklist",
        "task blocked",
        "outstanding mandatory",
        "what remains",
    ),
    "documents": ("documents am i missing", "missing documents", "document register"),
    "finance": ("how much money", "financial preparation", "financial obligations"),
    "deadlines": ("preparation deadlines", "upcoming deadlines", "preparation timeline"),
    "changes": ("requirements changed", "preparation changes"),
}


def requested_section(question: str) -> Section | None:
    question = question.casefold()
    return next(
        (section for section, words in KEYWORDS.items() if any(w in question for w in words)), None
    )


@dataclass(frozen=True)
class AccountPreparationContext:
    sessions: async_sessionmaker[AsyncSession]
    user: UUID
    tender: UUID

    async def explain(self, section: Section) -> Answer:
        async with self.sessions() as session:
            view = await active_view(session, self.user, self.tender)
        if not view:
            return Answer(
                answer="Start a bid preparation workspace to get a personalized explanation.",
                status="insufficient_evidence",
            )
        if view.stale:
            return Answer(
                answer="Your preparation workspace uses an older assessment or source revision.",
                status="insufficient_evidence",
                next_actions=[
                    "Run the current eligibility assessment and reconcile the workspace."
                ],
                preparation_status=view.readiness.status,
            )
        outstanding = [
            task
            for task in view.tasks
            if task.requirement_id
            and task.classification != "optional"
            and task.change != "superseded"
            and task.status not in {"prepared", "exempt", "not_applicable"}
        ]
        actions = list(view.readiness.blockers[:4])
        sources: list[Citation] = []
        if section in {"tasks", "overview", "documents"}:
            for task in outstanding[:5]:
                if section == "documents" and not task.document_ids:
                    continue
                actions.append(
                    f"{task.title}. {task.blockers[0] if task.blockers else task.next_action}"
                )
                sources.extend(task.citations)
        elif section == "finance":
            for term in view.finance.obligations[:8]:
                amount = (
                    f"INR {term.amount_inr:,.2f}"
                    if term.amount_inr is not None
                    else "Amount unknown"
                )
                waiver = " · Exemption applies" if term.exempt else ""
                actions.append(f"{term.name} · {amount} · {term.stage.replace('_', ' ')}{waiver}.")
                sources.extend(term.citations)
        elif section == "deadlines":
            now = datetime.now(UTC)
            for milestone in sorted(view.plan.milestones, key=lambda item: item.at):
                if milestone.official and milestone.at >= now:
                    when = milestone.at.astimezone(IST).strftime("%d %b %Y, %H:%M IST")
                    actions.append(f"{milestone.title} · {when}")
                    sources.extend(milestone.citations)
        else:
            for item in view.tasks:
                if item.requirement_id and item.change in {"added", "modified", "superseded"}:
                    actions.append(f"{item.title} · {item.change}")
                    if item.change != "superseded":
                        sources.extend(item.citations)

        citations = list({(item.url, item.quote): item for item in sources}.values())
        return Answer(
            answer=(
                "This explanation uses your deterministic bid preparation workspace. "
                f"{view.readiness.completed} of {view.readiness.mandatory} "
                "applicable mandatory tasks are prepared."
            ),
            status="answered",
            next_actions=actions[:10],
            preparation_status=view.readiness.status,
            preparation_sources=citations[:8],
        )
