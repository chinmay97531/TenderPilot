"""Capture a bounded public record. Never copy command output, env or transcripts."""

import argparse
import json
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGES = [
    "understand",
    "scope",
    "design",
    "implement",
    "verify",
    "debug",
    "release",
    "automate",
]
CHECKS = {
    "diff": ["git", "diff", "--check", "HEAD"],
    "links": ["python3", "scripts/competition/check.py"],
    "test": ["make", "test"],
    "evaluate": ["make", "evaluate"],
}
PRIVATE = re.compile(
    r"(?i)@|://|\.env|secret|password|bearer |private.key|credential|sk-[\w-]{10}|"
    r"AIza[\w-]{20}|AKIA[A-Z0-9]{16}|\d{10}|[A-Za-z0-9_]{36,}"
)


SENSITIVE = re.compile(
    r"(?i)(?:/Users/|/home/[^/\s]+/|[a-z]:\\users\\|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bBearer\s+[\w.~-]{15,}|"
    r"\b(?:sk-[\w-]{16,}|AIza[\w-]{25,}|AKIA[A-Z0-9]{16}|gh[pousr]_[\w]{20,}|"
    r"eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+)|://[^/\s]+:[^/\s]+@|"
    r"\b(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_./+-]{8,}|"
    r"(?<![\w.])(?:\+91[ -]?)?[6-9]\d{9}(?![\w.])|\b[A-Z]{5}\d{4}[A-Z]\b)"
)


def safe_path(name: str) -> str:
    path = ROOT / name
    if (
        Path(name).as_posix() != name
        or not (
            name in {"README.md", "Makefile", "AGENTS.md"}
            or name.startswith(("docs/", "backend/", "frontend/", "scripts/", ".github/workflows/"))
        )
        or not re.fullmatch(r"[A-Za-z0-9_./()\[\]-]+", name)
        or path.resolve() != path
        or not path.is_relative_to(ROOT)
        or name.startswith(("/", ".git/", "local-data/", ".verification/"))
        or any(part.startswith(".") and part != ".github" for part in path.parts[len(ROOT.parts) :])
        or PRIVATE.search(name)
    ):
        raise ValueError("Unsafe artifact path")
    return name


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--task",
        choices=[
            "audit",
            "evidence",
            "freshness",
            "evaluation",
            "bidder",
            "demo",
            "release",
            "benchmark",
        ],
        required=True,
    )
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--check", choices=CHECKS, required=True)
    parser.add_argument("--artifact", action="append", default=[])
    parser.add_argument("--model", default="unavailable")
    parser.add_argument(
        "--effort",
        choices=["minimal", "low", "medium", "high", "xhigh", "unavailable"],
        default="unavailable",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9.-]{1,30}", args.model) or PRIVATE.search(args.model):
        parser.error("Invalid model identifier")
    for name in args.artifact:
        try:
            path = ROOT / safe_path(name)
        except ValueError:
            parser.error("Unsafe artifact path")
        if not path.is_file():
            parser.error("Missing artifact")
        if path.suffix not in {".md", ".json", ".jsonl", ".csv"} or SENSITIVE.search(
            path.read_text()
        ):
            parser.error("Select a reviewed text artifact without sensitive data")
    code = subprocess.run(
        CHECKS[args.check],
        check=False,
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode
    names = git("diff", "--name-only", "HEAD").splitlines() + [
        name
        for name in args.artifact
        if name in git("ls-files", "--others", "--exclude-standard").splitlines()
    ]
    files = []
    for name in names:
        try:
            files.append(safe_path(name))
        except ValueError:
            continue
    print(
        json.dumps(
            dict(
                **vars(args),
                metadata_source="operator supplied or unavailable",
                timestamp=datetime.now(UTC).isoformat(),
                baseline=git("rev-parse", "--short", "HEAD"),
                changed=files,
                omitted=len(names) - len(files),
                exit_code=code,
            ),
            indent=2,
        )
    )
    raise SystemExit(code)


if __name__ == "__main__":
    main()
