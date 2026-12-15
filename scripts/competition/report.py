"""Local readiness snapshot, never infer a pass from a historical logfile."""

import subprocess
from datetime import UTC, datetime

from evidence import ROOT, git

checks = [
    "competition-check",
    "lint",
    "typecheck",
    "test",
    "test-migrations",
    "test-integration",
    "test-judge",
    "evaluate",
    "test-e2e",
    "benchmark",
]
report = ROOT / ".verification/readiness.md"
if report.resolve() != report:
    raise SystemExit("Use a repository-local output folder")
report.parent.mkdir(exist_ok=True)
results = {key: "Skipped" for key in checks}


def write():
    lines = [
        "# Local competition checks",
        f"{datetime.now(UTC).isoformat()} · {git('rev-parse', '--short', 'HEAD')} working tree",
        "",
    ]
    lines += [f"- {key} — {status}" for key, status in results.items()]
    for name in [
        "docs/competition/demo/assets/home-390.png",
        "docs/competition/final-scorecard.md",
        "docs/competition/evaluation/results.json",
        "local-data/evaluation/manifest.json",
    ]:
        if not (ROOT / name).is_file():
            lines.append(f"- Missing evidence — {name}")
    for name in ["backend/.venv", "frontend/node_modules"]:
        if not (ROOT / name).is_dir():
            lines.append(f"- Missing setup — {name}")
    lines.extend(
        [
            "- Skipped — live providers, remote CI and hosted scheduling.",
            "- Manual — review labels, consent, workshop deadline and publication.",
        ]
    )
    report.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--full",
        action="store_true",
        help="Also run isolated services, browser and performance tests",
    )
    args = parser.parse_args()
    write()
    for check in checks if args.full else checks[:4]:
        code = subprocess.run(["make", check], check=False, cwd=ROOT).returncode
        results[check] = "Passed" if code == 0 else "Failed"
        write()
    print(report.read_text())
    raise SystemExit(int("Failed" in results.values()))
