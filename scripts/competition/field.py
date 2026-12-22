"""Reproduce the public-PDF sample or summarize existing private results offline."""

import argparse
import hashlib
import json
import math
import re
import statistics
import time
from collections import Counter
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from evidence import ROOT

PRIVATE = ROOT / "local-data/evaluation/dec22"
LAB = ROOT / "docs/competition/evaluation"


def private(name):
    path = PRIVATE / name
    if path.parent != PRIVATE or path.resolve() != path:
        raise ValueError("Linked or unsafe sample path")
    return path


def sources():
    rows = json.loads((LAB / "field-sources.json").read_text())
    partitions = {}
    for row in rows:
        url = urlsplit(row["source_url"])
        if (
            not re.fullmatch("[a-z0-9-]+", row["document"])
            or not re.fullmatch("[a-f0-9]{64}", row["sha256"])
            or url.scheme != "https"
            or url.netloc not in ("iitk.ac.in", "www.iitb.ac.in")
            or not url.path.lower().endswith(".pdf")
            or url.query
            or url.fragment
        ):
            raise ValueError("Check source allowlist")
        if partitions.setdefault(row["tender"], row["split"]) != row["split"]:
            raise ValueError("Tender crosses partitions")
    for key in ("sha256", "document", "source_url"):
        if len({r[key] for r in rows}) != len(rows):
            raise ValueError("Duplicate source")
    return rows


def fetch():
    import httpx

    rows = sources()
    index = private("sources.json")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with httpx.Client(trust_env=False, timeout=30, follow_redirects=False) as client:
        for row in rows:
            target = private(row["document"] + ".pdf")
            if target.exists():
                data = target.read_bytes()
            else:
                time.sleep(1)
                with client.stream("GET", row["source_url"]) as response:
                    response.raise_for_status()
                    data = bytearray()
                    for piece in response.iter_bytes():
                        data.extend(piece)
                        if len(data) > 20 * 1024**2:
                            raise ValueError("Oversized PDF")
            if hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError("Source changed. Keep the original snapshot separate.")
            if not target.exists():
                with target.open("xb") as file:
                    file.write(data)
    if not index.exists():
        for row in rows:
            row["original_acquisition"] = row["acquired"]
            row["acquired"] = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
        with index.open("x") as file:
            json.dump(rows, file, indent=2)


def counts(rows):
    timings = sorted(r["assistant_ms"] for r in rows)
    reviewed = [q for q in rows if q["review"] == "human_reviewed"]
    expected = sum(len(q["expected"]) for q in reviewed)
    matched = sum(q["recalled"] for q in reviewed)
    slots = 5 * sum(bool(q["expected"]) for q in reviewed)
    return dict(
        prompts=len(rows),
        human_reviewed=len(reviewed),
        statuses=dict(Counter(r["status"] for r in rows)),
        citations=sum(len(r["citations"]) for r in rows),
        verified=sum(r["verified_citations"] for r in rows),
        reference_matches=sum(q["recalled"] for q in rows),
        reference_clauses=sum(len(q["expected"]) for q in rows),
        p50_ms=round(statistics.median(timings), 2) if timings else None,
        p95_ms=round(timings[math.ceil(len(rows) * 0.95) - 1], 2) if timings else None,
        precision5=sum(q["relevant_hits"] for q in reviewed if q["expected"]) / slots
        if slots
        else None,
        recall5=matched / expected if expected else None,
    )


def summarize():
    inventory = json.loads(private("inventory.json").read_text())
    results = PRIVATE / "real/results.json"
    if results.resolve() != results:
        raise ValueError("Linked results")
    data = json.loads(results.read_text())
    identifiers = {x["document"]: x["sha256"] for x in sources()}
    if (
        data["provider"] != "mock"
        or identifiers != {r["document"]: r["sha256"] for r in inventory}
        or any(identifiers[d["document"]] != d["sha256"] for d in data["documents"])
    ):
        raise ValueError("Unexpected inputs")
    splits = {x["document"]: x["split"] for x in sources()}
    rows = data["questions"]
    partitions = {}
    for key in ("development", "holdout"):
        sample = [q for q in rows if {splits[d] for d in q["documents"]} == {key}]
        partitions[key] = counts(sample)
    if sum(v["prompts"] for v in partitions.values()) != len(rows):
        raise ValueError("Question crosses partitions")
    stats = counts(rows)
    p, r = stats["precision5"], stats["recall5"]
    if p is not None and r is not None:
        stats["f1_at_5"] = 2 * p * r / (p + r) if p + r else 0
    report = dict(
        utc=data["utc"],
        revision=data["revision"],
        provider=data["provider"],
        documents=len(inventory),
        pages=sum(i["pages"] for i in inventory),
        text_pages=sum(i["text_pages"] for i in inventory),
        extraction=dict(Counter(i["quality"] for i in inventory)),
        queried_documents=len(data["documents"]),
        overall=stats,
        splits=partitions,
        reviewed_metrics=data["metrics"],
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["fetch", "summarize", "check"])
    args = parser.parse_args()
    if args.action == "fetch":
        fetch()
    elif args.action == "summarize":
        summarize()
    else:
        snapshot = json.loads((LAB / "field-study.json").read_text())
        stats = snapshot["overall"]
        for field in ("prompts", "verified", "citations", "reference_matches", "reference_clauses"):
            if stats[field] != sum(part[field] for part in snapshot["splits"].values()):
                raise ValueError("Inconsistent field study partition totals")
        if (
            snapshot["documents"] != len(sources())
            or stats["human_reviewed"]
            or sum(snapshot["extraction"].values()) != snapshot["documents"]
            or sum(stats["statuses"].values()) != stats["prompts"]
            or stats["verified"] > stats["citations"]
            or any(value is not None for value in snapshot["reviewed_metrics"].values())
        ):
            raise ValueError("Revisit published pilot claims")
