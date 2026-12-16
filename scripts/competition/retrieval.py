"""Replay independent clause labels against the frozen top five, without tuning."""

import json
from math import log2
from statistics import mean

from evidence import ROOT


def diagnose(questions: list[dict]) -> dict:
    rows = [q for q in questions if q["expected"] and q["review"] != "candidate"]
    clauses = sum(len(q["expected"]) for q in rows)
    ranks = []
    duplicates = returned = credited = 0
    ndcg = []
    first = []
    for q in rows:
        seen = set()
        covered = set()
        gain = 0.0
        hits = q["retrieved"][:5]
        for rank, hit in enumerate(hits, 1):
            key = (hit["document"], hit["page_start"], hit["page_end"], hit["text"])
            duplicates += int(key in seen)
            seen.add(key)
            returned += 1
            matches = {
                i
                for i, c in enumerate(q["expected"])
                if c["document"] == hit["document"]
                and hit["page_start"] <= c["page"] <= hit["page_end"]
                and c["excerpt"] in hit["text"]
            }
            new = matches - covered
            if new:
                ranks.extend([rank] * len(new))
                if not covered:
                    first.append(rank)
                credited += 1
                gain += 1 / log2(rank + 1)
                covered.update(new)
        ideal = sum(1 / log2(i + 2) for i in range(min(5, len(q["expected"]))))
        ndcg.append(gain / ideal)
    return dict(
        questions=len(rows),
        clauses=clauses,
        returned=returned,
        credited=credited,
        duplicates=duplicates,
        precision_5_ceiling=sum(min(5, len(q["expected"])) for q in rows) / (5 * len(rows)),
        precision_5=credited / (5 * len(rows)),
        precision_1=first.count(1) / len(rows),
        recall_1=ranks.count(1) / clauses,
        recall_3=sum(r <= 3 for r in ranks) / clauses,
        recall_5=len(ranks) / clauses,
        ndcg_5=mean(ndcg),
        mrr=sum(1 / r for r in first) / len(rows),
        annotated_context=credited / returned if returned else None,
        duplicate_rate=duplicates / returned if returned else None,
        citation_coverage=sum(any(c["verified"] for c in q["citations"]) for q in rows) / len(rows),
    )


if __name__ == "__main__":
    lab = ROOT / "docs/competition/evaluation"
    for name in ("initial/results.json", "results.json", "optimized/results.json"):
        print(
            name, json.dumps(diagnose(json.loads((lab / name).read_text())["questions"]), indent=2)
        )
