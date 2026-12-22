"""Render a compact stage ledger and trial comparison from reviewed public evidence."""

import argparse
import json
from datetime import datetime

from evidence import ROOT, SENSITIVE, safe_path
from transfer import PROMPT, START, TASKS, digest

PACK = ROOT / "docs/competition"
STAGES = "Understand Plan Build Test Review Document Ship Automate".split()


def render():
    record = json.loads((PACK / "execution.json").read_text())
    trials = json.loads((PACK / "evaluation/replay.json").read_text())
    rows = record["entries"]
    if [x["stage"] for x in rows] != STAGES or record["base"] != trials["revision"]:
        raise ValueError("Missing stages or inconsistent revisions")
    lines = [
        "# Codex execution ledger",
        "",
        f"{record['date']} IST · Local changes based on `{record['base']}` · "
        "[Machine record](execution.json)",
        "",
        record["scope"],
        "",
        record["settings"],
        "",
        "|Stage|Specialist and task|Outcome|",
        "|---|---|---|",
    ]
    for row in rows:
        if not datetime.fromisoformat(row["recorded"]).tzinfo:
            raise ValueError("Timestamps require an offset")
        for name in row["files"]:
            if not (ROOT / safe_path(name)).is_file():
                raise ValueError("Missing ledger evidence")
        lines.append(
            f"|{row['id']} · {row['stage']}|{row['role']} · {row['prompt']}|{row['result']}|"
        )
    lines += [
        "",
        "## Controlled follow-up",
        "",
        record["experiment"],
        "",
        "|Model|Effort|Gates|Command span|Elapsed seconds|",
        "|---|---|---|---|---|",
    ]
    for run in trials["trials"]:
        if run["baseline"] != digest(PROMPT + START) or list(run["tasks"]) != TASKS:
            raise ValueError("Inputs changed")
        seconds = run["ended"] - run["started"]
        count = sum(status == "pass" for status in run["tasks"].values())
        bar = "▰" * round(seconds / 3)
        lines.append(f"|`{run['model']}`|{run['effort']}|{count}/{len(TASKS)}|{bar}|{seconds}|")
    lines += [
        "",
        record["limits"],
        "",
        "[Prompt and checks](../../scripts/competition/transfer.py) · "
        "[Raw outcomes](evaluation/replay.json) · [Reproduction](model-exercises.md)",
        "",
        "## Verification and decisions",
        "",
    ]
    for row in rows:
        links = " · ".join(f"[{name.split('/')[-1]}](../../{name})" for name in row["files"])
        commands = " · ".join(f"`{cmd}`" for cmd in row["commands"])
        lines += [f"**{row['stage']}** · {links}", "", row["review"], "", commands, ""]
    text = "\n".join(lines)
    if SENSITIVE.search(text):
        raise ValueError("Review public ledger for sensitive content")
    return text


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    out = PACK / "execution.md"
    content = render()
    if cli.parse_args().check:
        if content != out.read_text():
            cli.error("Regenerate with python3 scripts/competition/execution.py")
    else:
        out.write_text(content)
