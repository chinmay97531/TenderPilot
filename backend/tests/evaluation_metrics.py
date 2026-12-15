"""Offline, extractive scoring. Ground truth never comes from retrieval output."""

import json
from pathlib import Path
from statistics import mean, median

TARGETS = {
    "recall_at_5": 0.95,
    "citation_correctness": 0.98,
    "answer_correctness": 0.90,
    "abstention_correctness": 0.95,
    "eligibility_agreement": 0.95,
}


def score(row: dict) -> dict:
    """An expected clause is identified by document, page and exact excerpt."""
    expected = row["expected"]
    ranks = []
    relevant = set()
    for clause in expected:
        for rank, hit in enumerate(row["retrieved"][:5], 1):
            if (
                hit["document"] == clause["document"]
                and hit["page_start"] <= clause["page"] <= hit["page_end"]
                and clause["excerpt"] in hit["text"]
            ):
                ranks.append(rank)
                relevant.add(rank)
                break
    citations = row["citations"]
    supported = [item for item in citations if item["verified"]]
    # The assistant renders structured findings separately from its status introduction.
    # A correct citation alone cannot rescue a missing or misattributed finding.
    findings = row["findings"]
    linked = [
        citation
        for finding in findings
        for citation in supported
        if citation["id"] == finding["source"] and citation["text"] == finding["text"]
    ]
    complete = all(
        any(
            item["document"] == clause["document"]
            and item["page_start"] <= clause["page"] <= item["page_end"]
            and item["text"] == clause["excerpt"]
            for item in linked
        )
        for clause in expected
    )
    abstained = row["status"] == "insufficient_evidence" and not citations and not findings
    answered = row["status"] in {"answered", "partially_answered", "conflicting_evidence"}
    grounded = (
        bool(findings)
        and len(linked) == len(findings)
        and len(supported) == len(citations)
        and len({ref["id"] for ref in supported}) == len(supported)
    )
    correct = answered and complete and grounded if expected else abstained
    failures = []
    if len(ranks) != len(expected):
        failures.append("retrieval_miss")
    if len(citations) != len(supported):
        failures.append("invalid_citation")
    if answered and not grounded:
        failures.append("missing_or_unsupported_finding")
    if row["status"] == "documents_not_ready":
        failures.append("documents_not_ready")
    if not correct:
        failures.append("missing_or_incorrect_answer" if expected else "failed_abstention")
    return {
        "recalled": len(ranks),
        "relevant_hits": len(relevant),
        "reciprocal_rank": 1 / min(ranks) if ranks else 0,
        "verified_citations": len(supported),
        "unsupported": answered and (not grounded or not expected),
        "answered": answered,
        "correct": correct,
        "failures": failures,
    }


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def summarize(questions: list[dict], eligibility: list[dict]) -> dict:
    rows = [q for q in questions if q["review"] != "candidate"]
    eligible = [r for r in eligibility if r["review"] != "candidate"]
    factual = [r for r in rows if r["expected"]]
    unknown = [r for r in rows if not r["expected"]]
    positives = [r for r in eligible if r["expected"] == "potentially_eligible"]
    negatives = [r for r in eligible if r["expected"] != "potentially_eligible"]
    metrics = {
        "recall_at_5": ratio(
            sum(r["recalled"] for r in factual), sum(len(r["expected"]) for r in factual)
        ),
        "precision_at_5": ratio(sum(r["relevant_hits"] for r in factual), 5 * len(factual)),
        "mean_reciprocal_rank": mean(r["reciprocal_rank"] for r in factual) if factual else None,
        "citation_correctness": ratio(
            sum(r["verified_citations"] for r in rows), sum(len(r["citations"]) for r in rows)
        ),
        "citation_coverage": ratio(
            sum(bool(r["verified_citations"]) for r in factual), len(factual)
        ),
        "answer_correctness": ratio(sum(r["correct"] for r in factual), len(factual)),
        "unsupported_answer_rate": ratio(
            sum(r["unsupported"] for r in rows), sum(r["answered"] for r in rows)
        ),
        "abstention_correctness": ratio(sum(r["correct"] for r in unknown), len(unknown)),
        "eligibility_agreement": ratio(sum(r["correct"] for r in eligible), len(eligible)),
        "false_positive_rate": ratio(
            sum(r["actual"] == "potentially_eligible" for r in negatives), len(negatives)
        ),
        "false_negative_rate": ratio(sum(not r["correct"] for r in positives), len(positives)),
    }
    timings = {}
    for group, sample in (("retrieval", rows), ("assistant", rows), ("eligibility", eligible)):
        values = sorted(r[group + "_ms"] for r in sample)
        if values:
            timings[group] = {
                "p50": median(values),
                "p95": values[(len(values) * 95 + 99) // 100 - 1],
            }
    return {
        "metrics": metrics,
        "latency_ms": timings,
        "counts": {
            "factual": len(factual),
            "unanswerable": len(unknown),
            "citations": sum(len(r["citations"]) for r in rows),
            "eligibility": len(eligible),
            "incompatible": sum(r["expected"] == "requirements_not_met" for r in eligible),
            "candidates": len(questions) + len(eligibility) - len(rows) - len(eligible),
        },
    }


def write_reports(directory: Path, result: dict) -> None:
    summary = summarize(result["questions"], result["eligibility"])
    result.update(summary)
    directory.mkdir(exist_ok=True, parents=True)
    lines = [
        f"# {result['corpus'].title()} evaluation · mock providers",
        "",
        f"Codex · {result['utc']} · {result['revision']} working tree · disposable PostgreSQL",
        "",
        f"{len(result['documents'])} PDFs. "
        + ", ".join(f"{value} {key}" for key, value in summary["counts"].items())
        + ".",
        "",
        "Answer correctness checks displayed findings against expected extracts and citation IDs. "
        "Citation correctness checks page fidelity. "
        "Neither measures live AI quality. Candidate labels are excluded from aggregates.",
        "",
        "|Metric|Result|Target|Proportion|",
        "|---|---:|---:|---|",
    ]
    for key, value in summary["metrics"].items():
        target = f"≥{TARGETS[key]:.0%}" if key in TARGETS else "—"
        label = key.replace("_at_", "@").replace("_", " ")
        if value is None:
            lines.append(f"|{label}|N/A|{target}|—|")
            continue
        blocks = round(value * 20)
        lines.append(f"|{label}|{value:.2%}|{target}|`{'█' * blocks}{'░' * (20 - blocks)}`|")
    lines += ["", "|Latency (ms)|P50|P95|", "|---|---:|---:|"]
    for group, values in summary["latency_ms"].items():
        lines.append(f"|{group}|{values['p50']:.3f}|{values['p95']:.3f}|")
    lines += ["", "## Diagnostics", ""]
    failures = [
        f"- {group} {i} · {', '.join(row['failures'])}"
        for group in ("questions", "eligibility")
        for i, row in enumerate(result[group], 1)
        if row["failures"]
    ]
    lines += failures or ["No failures recorded."]
    lines += ["", "[All rows and source hashes](results.json)", ""]
    for name, content in (
        ("report.md", "\n".join(lines)),
        ("results.json", json.dumps(result, indent=2, ensure_ascii=False) + "\n"),
    ):
        path = directory / name
        if path.is_symlink():
            raise ValueError("Output must be a regular file")
        path.write_text(content, encoding="utf-8")
