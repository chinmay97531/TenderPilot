"""Prepare private, hash-bound draft questions and validate explicit review decisions."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2] / "local-data/evaluation"
TOPICS = {
    "earnest money deposit": r"\bEMD\b|earnest money",
    "turnover": "turnover|turn over",
    "experience": "similar work|experience",
    "startup exemption": r"start[ -]?up",
    "MSME exemption": r"\b(?:MSME|MSE|Udyam)\b",
    "technical eligibility": r"eligibility|technical qualification",
    "submission deadline": r"last date|deadline|due date|closing date",
    "certificate": r"certificate|certification",
    "amendment": "corrigendum|amendment",
}


FIELD_TOPICS = {
    "tender ID": r"tender (?:id|no|reference)|NIT (?:no|number)|bid number",
    "buyer and department": r"department|division|buyer",
    "estimated contract value": r"estimated (?:cost|value)|cost put to tender",
    "tender fee": r"processing fee|tender fee|cost of tender",
    "required documents": r"documents (?:required|to be)|submit the following",
    "technical specifications": r"specifications?|technical bid",
    "delivery conditions": r"delivery|time (?:of|for) completion|completion period",
}


def safe(name: str) -> Path:
    path = ROOT / name
    if path.resolve() != path or path.parent != ROOT:
        raise ValueError("Use unlinked private corpus files")
    return path


def quote(value: str) -> str:
    # Prefix spreadsheet expressions when writing source text into review cells.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@", "'")) else value


def prepare() -> None:
    sources = json.loads(safe("sources.json").read_text())
    rows = []
    inventory = []
    for source in sources:
        key = source["document"]
        url = urlsplit(source["source_url"])
        date.fromisoformat(source["acquired"])
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", key)
            or url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Check source ID and URL")
        pdf = safe(key + ".pdf")
        if pdf.stat().st_size > 20 * 1024**2:
            raise ValueError("PDF too large")
        digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
        with TemporaryDirectory(dir=ROOT) as tmp:
            result = Path(tmp) / "pages.json"
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.services.pdf_extract",
                    str(pdf),
                    "200",
                    "512",
                    "60",
                    str(result),
                ],
                check=True,
                timeout=70,
            )
            extraction = json.loads(result.read_text())
        pages = extraction["pages"]
        inventory.append(
            dict(
                source,
                sha256=digest,
                pages=extraction["page_count"],
                quality=extraction["status"],
                error=extraction.get("error_code"),
                text_pages=sum(bool(p["normalized_text"]) for p in pages),
                review="candidate",
            )
        )
        for topic, pattern in TOPICS.items():
            for page in pages:
                line = next(
                    (
                        s
                        for s in page["original_text"].splitlines()
                        if re.search(pattern, s, re.I) and 14 <= len(s) <= 350
                    ),
                    None,
                )
                if line:
                    rows.append(
                        [
                            key,
                            digest,
                            "What does this notice specify about " + topic + "?",
                            page["page_number"],
                            quote(line),
                            "candidate",
                        ]
                    )
                    break
    # Preserve existing corrections. Use a new, reviewed snapshot for changes.
    if safe("review.csv").exists() or safe("inventory.json").exists():
        raise ValueError(
            "Archive the existing review and inventory before preparing another snapshot"
        )
    safe("inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    with safe("review.csv").open("x", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["document", "sha256", "question", "page", "excerpt", "review"])
        writer.writerows(rows)
    print(len(inventory), "sources,", len(rows), "draft rows. Check inventory and PDF pages.")


def compile_manifest() -> None:
    sources = json.loads(safe("inventory.json").read_text())
    docs = {s["document"]: s for s in sources}
    questions = []
    with safe("review.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            key = row["document"]
            status = row["review"]
            if status == "exclude":
                continue
            if (
                status not in {"candidate", "human_reviewed"}
                or row["sha256"] != docs[key]["sha256"]
            ):
                raise ValueError("Invalid review state or digest")
            excerpt = row["excerpt"].removeprefix("'")
            if not row["question"].strip() or bool(excerpt) != bool(row["page"]):
                raise ValueError("Require question and paired page/excerpt")
            expected = (
                [dict(document=key, page=int(row["page"]), excerpt=excerpt)] if excerpt else []
            )
            questions.append(
                dict(question=row["question"], documents=[key], expected=expected, review=status)
            )
    if not questions:
        raise ValueError("Add review rows before evaluating")
    documents = [
        {k: s[k] for k in ("document", "sha256", "tender", "source_url", "version", "kind")}
        for s in sources
        if any(s["document"] in q["documents"] for q in questions)
    ]
    for doc in documents:
        if hashlib.sha256(safe(doc["document"] + ".pdf").read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError("Source changed since extraction")
    with safe("manifest.json").open("x") as f:
        json.dump(dict(documents=documents, questions=questions), f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "compile"])
    parser.add_argument("--field", action="store_true", help="Use the separate dec22 sample")
    args = parser.parse_args()
    if args.field:
        ROOT = ROOT / "dec22"
        TOPICS.update(FIELD_TOPICS)
    if args.action == "prepare":
        prepare()
    else:
        compile_manifest()
