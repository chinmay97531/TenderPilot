"""Extract only bounded numeric workload results from the guarded harness."""

import json
from pathlib import Path

from evidence import ROOT

SIZES = (1000, 10000, 50000)
WORKLOADS = (
    "catalog_listing",
    "catalog_search",
    "catalog_detail",
    "catalog_overview",
    "catalog_imported",
    "eligibility_public",
    "hybrid_preview",
    "recommendations_cold",
    "recommendations_warm",
    "alerts_next_dispatches",
)


def collect(folder: Path) -> list[dict]:
    results = []
    for size in SIZES:
        file = folder / f"catalog-{size}.jsonl"
        if file.resolve() != file:
            raise ValueError("Use unlinked benchmark results")
        meta, *rows, end = map(json.loads, file.read_text().splitlines())
        if meta["tenders"] != size or "python_peak_rss_bytes" not in end:
            raise ValueError("Incomplete benchmark")
        workloads = {}
        for row in rows:
            name = row["workload"]
            if name in workloads or not name.replace("_", "").isalpha():
                raise ValueError("Unexpected workload")
            workloads[name] = {
                k: row[k]
                for k in (
                    "samples",
                    "request_ms",
                    "sql_calls",
                    "runner_cpu_ms",
                    "serial_ops_per_second",
                )
            }
        results.append({"environment": meta, "workloads": workloads, **end})
    return results


def table(data: list[dict]) -> str:
    lines = [
        "|Workload|1,000|10,000|50,000|SQL calls at 50k|",
        "|---|---:|---:|---:|---:|",
    ]
    if [r["environment"]["tenders"] for r in data] != list(SIZES):
        raise ValueError("Unexpected scales")
    for key in WORKLOADS:
        cells = []
        for row in data:
            measurement = row["workloads"][key]
            times = measurement["request_ms"]
            if measurement["samples"] != 30 or not 0 < times["p50"] <= times["p95"]:
                raise ValueError("Invalid latency summary")
            cells.append(f"{times['p50']:.2f} / {times['p95']:.2f}")
        sql = data[-1]["workloads"][key]["sql_calls"]
        lines.append("|" + "|".join([key, *cells, str(sql["min"]) + "–" + str(sql["max"])]) + "|")
    return "\n".join(lines)


def check_budgets(data: list[dict]) -> None:
    """Reject additional database round trips, independent of shared runner speed."""
    limits = {
        "catalog_listing": 2,
        "catalog_overview": 4,
        "catalog_detail": 3,
        "catalog_search": 2,
        "recommendations_warm": 5,
        "alerts_next_dispatches": 60,
    }
    for run in data:
        loads = run["workloads"]
        if sum(item["samples"] for item in loads.values()) != 511:
            raise ValueError("Benchmark sample count changed")
        for name, limit in limits.items():
            item = loads[name]
            if item["sql_calls"]["max"] > limit:
                raise ValueError(f"SQL budget exceeded for {name}")
            if item["request_ms"]["p99"] < item["request_ms"]["p95"]:
                raise ValueError(f"Invalid latency percentiles for {name}")


if __name__ == "__main__":
    folder = ROOT / ".verification/performance"
    results = collect(folder)
    print(table(results))
    (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    check_budgets(results)
