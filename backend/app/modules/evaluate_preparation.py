"""Evaluate readiness offline, optionally against separately annotated approved plans."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from pydantic import AwareDatetime, TypeAdapter

from app.accounts.schemas import Input
from app.preparation.engine import evaluate_tasks, financial_summary, readiness
from app.preparation.evaluation import NOW, cases
from app.preparation.schemas import Plan, ReadinessStatus


class AnnotatedPlan(Input):
    title: str
    plan: Plan
    now: AwareDatetime
    current_deadline: AwareDatetime | None
    expected: ReadinessStatus
    stale: bool = False
    archived: bool = False
    required_documents: list[str] | None = None
    expected_amounts: dict[str, str] | None = None
    expected_citations: list[str] | None = None


def evaluate(rows: list[AnnotatedPlan]) -> dict[str, object]:
    start = perf_counter()
    missed = []
    false_positive = 0
    for row in rows:
        tasks = evaluate_tasks(row.plan, row.now)
        result = readiness(
            row.plan,
            tasks,
            row.now,
            stale=row.stale,
            archived=row.archived,
            current_deadline=row.current_deadline,
        )
        finances = financial_summary(row.plan)
        actual = {
            "expenses": str(finances.upfront_expenses_inr),
            "refundable": str(finances.upfront_refundable_inr),
        }
        urls = {source.url for task in tasks for source in task.citations}
        documents = {entry.title for entry in row.plan.documents}
        good = result.status == row.expected
        if row.required_documents is not None:
            good &= set(row.required_documents).issubset(documents)
        if row.expected_amounts is not None:
            good &= all(actual.get(key) == amount for key, amount in row.expected_amounts.items())
        if row.expected_citations is not None:
            good &= set(row.expected_citations).issubset(urls)
        if not good:
            missed.append(row.title)
        if result.status == "checklist_completed" and row.expected != result.status:
            false_positive += 1
    return {
        "scenarios": len(rows),
        "matched": len(rows) - len(missed),
        "mismatches": missed,
        "false_positive_readiness": false_positive,
        "elapsed_ms": round((perf_counter() - start) * 1000, 3),
    }


def synthetic() -> list[AnnotatedPlan]:
    return [
        AnnotatedPlan(
            title=item.title,
            plan=item.plan,
            now=NOW,
            current_deadline=item.current_deadline,
            expected=item.expected,
            stale=item.stale,
            archived=item.archived,
        )
        for item in cases()
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, help="Local approved JSON array of annotated plans")
    argument = parser.parse_args()
    prepared = (
        synthetic()
        if argument.fixture is None
        else TypeAdapter(list[AnnotatedPlan]).validate_json(argument.fixture.read_bytes())
    )
    report = evaluate(prepared)
    print(json.dumps(report))
    return int(report["matched"] != report["scenarios"])


if __name__ == "__main__":
    raise SystemExit(main())
