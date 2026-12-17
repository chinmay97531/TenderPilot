"""Render public evidence from frozen, sanitized results. No credentials or network."""

import argparse
import json
from datetime import datetime
from statistics import mean

from model_budget import LAB, LUNA, MODELS, SOL, TERRA, projections

PACK = LAB.parent
OUT = PACK / "model-evaluation.md"
CHART = LAB / "model-study.svg"
D = json.loads((LAB / "model-results.json").read_text())
RUNS = json.loads((LAB / "model-trials.json").read_text())["runs"]
BASE, STRESS, REAL = D["synthetic"], D["stress"], D["real"]
P = projections(D["lengths"])


def pct(v):
    return f"{v:.1%}"


def chart():
    """Comparable scales within panels. Each bar is derived from a frozen measure."""
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 506" role="img" '
        'aria-labelledby="title desc">',
        '<title id="title">Offline study and modeled spend</title>',
        '<desc id="desc">Synthetic recall, supported pages, effort timings '
        "and monthly inference costs. Tables below provide exact values.</desc>",
        '<rect width="960" height="506" fill="#f1f5f9" rx="18"/>',
    ]

    def label(x, y, s, size=15, color="#16304b", weight=500):
        items.append(
            f'<text x="{x}" y="{y}" font-family="Arial,sans-serif" '
            f'font-size="{size}" font-weight="{weight}" fill="{color}">{s}</text>'
        )

    def panel(x, y, title, rows, bound, kind="measured"):
        color = "#087971" if kind == "measured" else "#b45309"
        items.append(f'<rect x="{x}" y="{y}" width="454" height="228" fill="white" rx="12"/>')
        label(x + 17, y + 25, kind.upper(), 12, color, 700)
        label(x + 17, y + 54, title, 19, weight=700)
        for i, (name, value, display) in enumerate(rows):
            base = y + 84 + i * 29
            label(x + 17, base, name)
            for width, fill in [(192, "#e5edf3"), (192 * value / bound, color)]:
                items.append(
                    f'<rect x="{x + 152}" y="{base - 12}" width="{width:.3f}" height="13" '
                    f'rx="3" fill="{fill}"/>'
                )
            label(x + 356, base, display, 15, weight=700)

    panel(
        16,
        16,
        "Stress set · clause recall at five",
        [(k, r["recall"][1], pct(r["recall"][1])) for k, r in STRESS["retrieval"].items()],
        1,
    )
    panel(
        490,
        16,
        "Evidence quality · stress set",
        [
            (k, STRESS["metrics"][field], pct(STRESS["metrics"][field]))
            for k, field in [
                ("Page fidelity", "citation_correctness"),
                ("Answer match", "answer_correctness"),
                ("Abstention", "abstention_correctness"),
                ("Unsupported", "unsupported_answer_rate"),
            ]
        ],
        1,
    )
    by_effort = {
        k: [r["seconds"] for r in RUNS if r["effort"] == k] for k in ["low", "medium", "high"]
    }
    panel(
        16,
        260,
        "Codex · mean task bundle time",
        [(k, mean(v), f"{mean(v):.1f} s") for k, v in by_effort.items()],
        30,
    )
    costs = P["monthly"]["10000"]
    panel(
        490,
        260,
        "Monthly inference · 10,000 users",
        [(k, costs[k], f"${costs[k]:,.2f}") for k in ("sol", "routed", "hybrid", "cached", "luna")],
        costs["sol"],
        "estimated",
    )
    return "\n".join(items + ["</svg>\n"])


def heatmap():
    """Each cell includes its value, including when all cells in a row tie."""
    rows = sorted(
        RUNS, key=lambda r: (r["configuration"], ["low", "medium", "high"].index(r["effort"]))
    )
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 256" role="img" '
        'aria-label="Task test rates and offline evidence quality">',
        '<rect width="940" height="256" fill="#edf3f7" rx="12"/>',
    ]

    def label(x, y, text, fg="#16304b"):
        items.append(
            f'<text x="{x}" y="{y}" font-family="Arial,sans-serif" '
            f'font-size="16" font-weight="600" fill="{fg}">{text}</text>'
        )

    def cell(x, y, value, positive=True):
        color = "#07675f" if positive else "#934404"
        items.append(f'<rect x="{x}" y="{y}" width="92" height="29" rx="4" fill="{color}"/>')
        label(x + 12, y + 20, pct(value), "white")

    label(15, 26, "Codex test pass rate by task and effort")
    for i, name in enumerate(["Guide", "Isolation", "SQL"]):
        label(252 + i * 98, 54, name)
    for j, row in enumerate(rows):
        y = 63 + j * 31
        label(15, y + 20, row["configuration"] + " / " + row["effort"])
        for i, n in enumerate([6, 4, 3]):
            cell(242 + i * 98, y, row["replay"][i] / n, row["replay"][i] == n)
    label(558, 26, "Offline controls")
    label(735, 54, "Core")
    label(833, 54, "Stress")
    for j, (name, key) in enumerate(
        [
            ("Page fidelity", "citation_correctness"),
            ("Quote match", "answer_correctness"),
            ("Unsupported", "unsupported_answer_rate"),
            ("Abstention", "abstention_correctness"),
        ]
    ):
        y = 63 + j * 39
        label(558, y + 20, name)
        for i, src in enumerate([BASE, STRESS]):
            value = src["metrics"][key]
            cell(726 + 98 * i, y, value, value == (0 if j == 2 else 1))
    return "\n".join(items + ["</svg>\n"])


def table(head, rows):
    return "\n".join(
        ["|" + head + "|", "|" + "---|" * (head.count("|") + 1)]
        + ["|" + "|".join(map(str, row)) + "|" for row in rows]
    )


def report():
    ranking = []
    for key, data in [("Core", BASE), ("Stress", STRESS)]:
        for mode, r in data["retrieval"].items():
            ranking.append(
                [
                    key + " / " + mode,
                    *map(pct, r["recall"]),
                    pct(r["precision5"]),
                    round(r["mrr"], 3),
                    round(r["ndcg10"], 3),
                    r["first"]["p95"],
                    r["repeat"]["p95"],
                ]
            )
    runs = table(
        "Codex configuration|Effort|Guide|Isolation|SQL|First pass|Seconds",
        [
            [
                r["configuration"],
                r["effort"],
                *[f"{n}/{n}" for n in r["replay"]],
                f"{sum(r['first_pass'])}/13",
                r["seconds"],
            ]
            for r in sorted(
                RUNS,
                key=lambda r: (
                    r["configuration"],
                    ["low", "medium", "high"].index(r["effort"]),
                ),
            )
        ],
    )
    plans = table(
        "Cap|Models|Calls|Input|Output|Expected USD|Reserved USD",
        [
            [
                name,
                len(row["models"]),
                row["calls"],
                row["input"],
                row["output"],
                f"{row['estimate']:.5f}",
                f"{row['reserve']:.5f}",
            ]
            for name, row in P["plans"].items()
        ],
    )
    money = table(
        "Users|Luna|Sol|Routed|Hybrid|Cached|Async batch",
        [[n, *[f"{v:,.2f}" for v in row.values()]] for n, row in P["monthly"].items()],
    )
    idx = P["indices"]
    sizes = table(
        "Documents|Small USD|Large USD|Small GB|Large GB",
        [
            [n, *[v[n][field] for field in ["usd", "gb"] for v in idx.values()]]
            for n in next(iter(idx.values()))
        ],
    )
    sample = table(
        "Probe|Correct|Total|Rate",
        [[key, a, b, pct(a / b)] for key, (a, b) in STRESS["groups"].items()],
    )
    latencies = table(
        "Assistant path|n|Mean ms|P50|P95|P99",
        [
            [
                k,
                *[v["assistant_ms"].get(q, "—") for q in ("n", "mean", "p50", "p95", "p99")],
            ]
            for k, v in [("Core", BASE), ("Stress", STRESS), ("Real pilot", REAL)]
        ],
    )
    models = table(
        "API ID|Input|Cached|Output|Fixed effort",
        [
            [
                f"[{m}]({MODELS[m]['url']})",
                *MODELS[m]["usd_million"],
                " · ".join(MODELS[m]["effort"]),
            ]
            for m in ("gpt-6.3-astra", SOL, TERRA, LUNA, "gpt-5.4-mini")
        ],
    )
    ranking_table = table("Set / mode|R@1|R@5|R@10|P@5|MRR|nDCG@10|First P95|Repeat P95", ranking)
    body = OUT.read_text()
    for block in [plans, sizes, money, sample, runs, models, latencies, ranking_table]:
        if block not in body:
            raise ValueError("Report out of sync: " + block.splitlines()[0])
    expected = {(m, e) for m in [LUNA, SOL] for e in ["low", "medium", "high"]}
    if len(RUNS) != 6 or expected != {(r["configuration"], r["effort"]) for r in RUNS}:
        raise ValueError("Trial coverage changed")
    if len(D["replications"]) != 2:
        raise ValueError("Missing study replications")
    for replay in D["replications"]:
        for cohort in ("synthetic", "stress", "real"):
            first, fresh = D[cohort], replay[cohort]
            if any(first[key] != fresh[key] for key in ("prompts", "verified", "statuses")):
                raise ValueError("Review repeated answer counts")
            for metric in ("answer_correctness", "unsupported_answer_rate"):
                if first["metrics"][metric] != fresh[metric]:
                    raise ValueError("Review repeated answer metrics")
            for mode, row in fresh.get("retrieval", {}).items():
                if row["recall"][1] != first["retrieval"][mode]["recall"][1]:
                    raise ValueError("Review repeated recall")
    for run in RUNS:
        delta = datetime.fromisoformat(run["last_command"]) - datetime.fromisoformat(
            run["first_command"]
        )
        if not (
            delta.total_seconds() == run["seconds"]
            and run["baseline"] == RUNS[0]["baseline"]
            and run["first_pass"] == run["replay"] == [6, 4, 3]
            and run["iterations"] == [1, 1, 1]
        ):
            raise ValueError("Recheck trial receipts")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    opts = cli.parse_args()
    report()
    for file, image in [(CHART, chart()), (LAB / "model-comparison.svg", heatmap())]:
        if opts.check:
            if image != file.read_text():
                raise ValueError("Chart out of sync")
        else:
            file.write_text(image)
    print("Verified tables, trial receipts and chart data")
