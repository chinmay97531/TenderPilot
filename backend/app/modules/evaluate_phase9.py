"""Evaluate the Phase 9 deterministic matcher against annotated synthetic scenarios."""

import json
from time import perf_counter

from app.eligibility.engine import assess
from app.eligibility.evaluation import CASES as PRIOR
from app.eligibility.evaluation import ON as PRIOR_DATE
from app.eligibility.phase9_evaluation import CASES, ON
from app.eligibility.rules import RuleSet


def evaluate() -> dict[str, int | float]:
    start = perf_counter()
    summary = dict(
        scenarios=len(CASES),
        overall=0,
        rules=0,
        matched_rules=0,
        false_positive=0,
        sources=0,
        valid_sources=0,
        abstentions=0,
        matched_abstentions=0,
    )
    for index, case in enumerate(CASES):
        output = assess(
            RuleSet(rules=list(case.rules), complete=case.complete),
            case.declaration,
            PRIOR_DATE if index < len(PRIOR) else ON,
            None,
            require_readiness=index >= len(PRIOR),
        )
        summary["overall"] += output.overall == case.overall
        summary["false_positive"] += (
            output.overall == "potentially_eligible" and case.overall != output.overall
        )
        if case.overall in ("manual_review_required", "more_information_required"):
            summary["abstentions"] += 1
            summary["matched_abstentions"] += output.overall == case.overall
        for finding, rule, expected in zip(output.findings, case.rules, case.expected, strict=True):
            summary["rules"] += 1
            summary["matched_rules"] += finding.status == expected
            expected_sources = rule.evidence + (
                rule.exemption_evidence if expected in {"exempted", "conditional"} else []
            )
            summary["sources"] += len(expected_sources)
            summary["valid_sources"] += sum(
                source in finding.evidence for source in expected_sources
            )
    return {**summary, "elapsed_ms": round((perf_counter() - start) * 1000, 3)}


def main() -> int:
    result = evaluate()
    print(json.dumps(result))
    return int(
        result["overall"] != result["scenarios"] or result["matched_rules"] != result["rules"]
    )


if __name__ == "__main__":
    raise SystemExit(main())
