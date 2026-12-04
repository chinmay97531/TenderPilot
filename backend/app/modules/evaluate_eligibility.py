"""Run the deterministic eligibility engine against synthetic, annotated cases."""

import json
from time import perf_counter

from app.eligibility.engine import assess
from app.eligibility.evaluation import CASES, ON
from app.eligibility.rules import RuleSet


def evaluate() -> dict[str, int | float]:
    start = perf_counter()
    summary = dict(
        synthetic_profiles=len(CASES),
        rule_cases=0,
        rule_matches=0,
        overall_matches=0,
        false_positive=0,
        false_negative=0,
        exemption_cases=0,
        exemption_matches=0,
        unknown_cases=0,
        unknown_matches=0,
        preserved_citations=0,
        citations=0,
    )
    for case in CASES:
        result = assess(
            RuleSet(rules=list(case.rules), complete=case.complete), case.declaration, ON, None
        )
        summary["overall_matches"] += result.overall == case.overall
        summary["false_positive"] += (
            result.overall == "potentially_eligible" and case.overall != result.overall
        )
        summary["false_negative"] += (
            case.overall == "potentially_eligible" and case.overall != result.overall
        )
        for row, requirement, expected in zip(
            result.findings, case.rules, case.expected, strict=True
        ):
            summary["rule_cases"] += 1
            summary["rule_matches"] += row.status == expected
            summary["citations"] += len(requirement.evidence)
            summary["preserved_citations"] += sum(
                item in row.evidence for item in requirement.evidence
            )
            if requirement.exemption is not None:
                summary["exemption_cases"] += 1
                summary["exemption_matches"] += row.status == expected
            if expected == "information_required":
                summary["unknown_cases"] += 1
                summary["unknown_matches"] += row.status == expected
    return {**summary, "latency_ms": round((perf_counter() - start) * 1000, 3), "real_tenders": 0}


def main() -> int:
    result = evaluate()
    print(json.dumps(result))
    return int(
        result["rule_cases"] != result["rule_matches"] or result["overall_matches"] != len(CASES)
    )


if __name__ == "__main__":
    raise SystemExit(main())
