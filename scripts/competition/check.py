"""Offline link, required artifact and publication checks. Never print matched values."""

import json
import re
import sys
from statistics import median
from urllib.parse import unquote, urlsplit

from evidence import ROOT, SENSITIVE, safe_path
from performance import SIZES, check_budgets, table
from retrieval import diagnose

PACK = ROOT / "docs/competition"
LINK = re.compile(r"""\]\(([^)\s]+)\)|(?:href|src)=["']([^"']+)["']""")


def check() -> list[str]:
    errors = []
    for artifact in (
        "JUDGE_START_HERE.md",
        "optimization-session.md",
        "model-exercises.md",
        "model-evaluation.md",
        "model-evaluation.pdf",
        "evaluation/model-inventory.json",
        "evaluation/model-results.json",
        "evaluation/model-trials.json",
        "evaluation/model-study.svg",
        "demo/assets/tour.en.srt",
        "demo/assets/tour.en.vtt",
        "demo/assets/tour.mp4",
        "demo/assets/tour-poster.png",
        "submission-checklist.md",
        "demo/narration.md",
        "benchmarks/navigation.json",
        "benchmarks/audit.json",
        "benchmarks/catalog-study.json",
        "evidence-pack.md",
        "codex-sessions.md",
        "model-selection.md",
        "lifecycle-matrix.md",
        "evaluation/results.json",
        "evaluation/report.md",
        "demo/judge-walkthrough.md",
        "final-review.md",
        "final-scorecard.md",
        "performance.md",
        "benchmarks/initial.json",
        "benchmarks/results.json",
        "demo/assets/walkthrough.webm",
        "demo/assets/impact-390.png",
    ):
        if not (PACK / artifact).is_file():
            errors.append("Missing " + artifact)
    for name, headings in {
        "final-review.md": ("Baseline audit", "Completion audit", "Requirements by phase"),
        "submission-checklist.md": ("Publication review", "Release procedure"),
        "lifecycle-matrix.md": ("Capability fit", "Human decisions"),
        "model-selection.md": ("Task records",),
        "demo/recording-guide.md": ("Original recording",),
    }.items():
        page = PACK / name
        for heading in headings:
            if not page.is_file() or not re.search(
                rf"^##+ {heading}$", page.read_text(), re.MULTILINE
            ):
                errors.append(f"Missing {heading} in {name}")
    for path in [ROOT / "README.md", *(ROOT / "docs").rglob("*")]:
        if path.is_symlink():
            errors.append("Unexpected documentation symlink")
            continue
        if not path.is_file() or path.suffix not in {
            ".md",
            ".json",
            ".jsonl",
            ".csv",
            ".html",
            ".txt",
        }:
            continue
        content = path.read_text()
        name = path.relative_to(ROOT)
        if path.is_relative_to(PACK):
            for i, line in enumerate(content.splitlines(), 1):
                if SENSITIVE.search(line):
                    errors.append(f"Review sensitive data in {name} line {i}")
        if path.suffix != ".md":
            continue
        for pair in LINK.findall(re.sub(r"```.*?```", "", content, flags=re.DOTALL)):
            url = urlsplit(pair[0] or pair[1])
            if url.scheme or url.netloc:
                continue
            target = (path.parent / unquote(url.path)).resolve() if url.path else path
            if not target.is_relative_to(ROOT) or not target.exists():
                errors.append(f"Broken local link in {name} to {url.path}")
            elif url.fragment and target.suffix == ".md":
                body = target.read_text()
                ids = {
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                    for h in re.findall(r"^#+ (.+)$", body, re.MULTILINE)
                }
                if unquote(url.fragment) not in ids and f'id="{url.fragment}"' not in body:
                    errors.append(f"Broken heading in {name} to {url.fragment}")
    if not errors:
        for snapshot in ("initial/results.json", "results.json", "optimized/results.json"):
            result = json.loads((PACK / "evaluation" / snapshot).read_text())
            replay = diagnose(result["questions"])
            for metric in ("precision_5", "recall_5", "mrr", "citation_coverage"):
                field = {
                    "precision_5": "precision_at_5",
                    "recall_5": "recall_at_5",
                    "mrr": "mean_reciprocal_rank",
                }.get(metric, metric)
                if abs(replay[metric] - result["metrics"][field]) > 1e-9:
                    errors.append("Retrieval replay mismatch for " + metric)
        for name in ("before", "after"):
            run = json.loads((PACK / f"benchmarks/controlled-{name}.json").read_text())
            table(run)
            if any(sum(w["samples"] for w in scale["workloads"].values()) != 511 for scale in run):
                errors.append("Incomplete controlled run")
        data = json.loads((PACK / "benchmarks/results.json").read_text())
        if table(data) not in (PACK / "performance.md").read_text():
            errors.append("Performance table differs from recorded results")
        report = (PACK / "performance.md").read_text()
        study = json.loads((PACK / "benchmarks/catalog-study.json").read_text())
        runs = [study[name] for name in ("before", "grouped", "candidate")]
        for run in runs:
            table(run)
        check_budgets(study["candidate"])
        terminal = json.loads((PACK / "benchmarks/terminal.json").read_text())
        table(terminal)
        check_budgets(terminal)
        for size, *scales in zip(SIZES, *runs, strict=True):
            cells = []
            for scale in scales:
                overview = scale["workloads"]["catalog_overview"]
                times = overview["request_ms"]
                cells.append("/".join(f"{times[p]:.2f}" for p in ("p50", "p95", "p99")))
            if f"|{size:,}|" + "|".join(cells) + "|" not in report:
                errors.append(f"Catalog comparison mismatch at {size}")
        initial = json.loads((PACK / "benchmarks/initial.json").read_text())
        for name in (
            "catalog_listing",
            "catalog_search",
            "recommendations_cold",
            "recommendations_warm",
            "eligibility_public",
            "hybrid_preview",
            "alerts_next_dispatches",
        ):
            pairs = []
            for before, after in zip(initial, data, strict=True):
                old = before["workloads"][name]["request_ms"]["p95"]
                new = after["workloads"][name]["request_ms"]["p95"]
                pairs.append(f"{old} → {new}")
            if "|" + name + "|" + "|".join(pairs) + "|" not in report:
                errors.append("Initial comparison mismatch for " + name)
        nav = json.loads((PACK / "benchmarks/navigation.json").read_text())["load_ms"]
        for key in ("fresh", "reload"):
            samples = sorted(nav[key])
            if (
                len(samples) != 20
                or samples[0] <= 0
                or f"|{key}|20|{median(samples):.2f}|{samples[18]:.2f}|" not in report
            ):
                errors.append("Browser navigation summary mismatch for " + key)
        repeat = json.loads((PACK / "benchmarks/audit.json").read_text())
        if table(repeat) not in report:
            errors.append("Audit benchmark table mismatch")
        for scale in data + repeat:
            if sum(item["samples"] for item in scale["workloads"].values()) != 511:
                errors.append("Benchmark sample count mismatch")
    return errors


if __name__ == "__main__":
    for bad in (
        "./local-data/a.md",
        "docs/../local-data/a.md",
        "../outside",
        ".env",
        "docs/user@example.org",
        "/tmp/path",
        "docs/private-key",
    ):
        try:
            safe_path(bad)
        except ValueError:
            continue
        sys.exit("Unsafe path accepted")
    for value in (
        "user@example.org",
        "Bearer " + "a" * 24,
        "sk-" + "a" * 30,
        "/Users/example/local",
    ):
        if not SENSITIVE.search(value):
            sys.exit("Publication detector self-test failed")
    problems = check()
    if problems:
        sys.exit("\n".join(problems))
    print("Required evidence, local documentation links and publication checks passed.")
