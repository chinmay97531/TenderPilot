"""Aggregate opt-in application probes without publishing private inputs or results."""

import argparse
import asyncio
import hashlib
import io
import json
import math
import re
import statistics
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import pdfplumber
from PIL import Image, ImageDraw, ImageFilter
from study_cases import cases, fixtures

from app.retrieval.provider import MockEmbeddings

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "local-data/evaluation"


def read(p):
    if not p.is_relative_to(ROOT) or p.resolve() != p:
        raise ValueError("Linked input")
    return json.loads(p.read_text())


def timing(values):
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": round(statistics.mean(values), 4),
        **{
            f"p{q}": round(ordered[math.ceil(len(values) * q / 100) - 1], 4)
            for q in [50, 95, 99]
            if q < 99 or len(values) >= 100
        },
    }


def ranks(rows, strategy):
    first = []
    repeated = []
    hits = Counter()
    rr = []
    gains = []
    relevant = 0
    slots = 0
    for row in rows:
        labels = row["expected"]
        for probe in row["probes"]:
            if probe["mode"] != strategy:
                continue
            (first if probe["repeat"] == 0 else repeated).append(probe["ms"])
            if not labels:
                continue
            relevant += len(labels)
            covered = set()
            positions = []
            for rank, hit in enumerate(probe["hits"], 1):
                indices = {
                    k
                    for k, c in enumerate(labels)
                    if c["document"] == hit["document"]
                    and hit["page_start"] <= c["page"] <= hit["page_end"]
                    and c["excerpt"] in hit["text"]
                }
                new = indices - covered
                if new:
                    positions.append(rank)
                    for depth in (1, 5, 10):
                        if rank <= depth:
                            hits[depth] += len(new)
                    slots += int(rank <= 5)
                covered.update(indices)
            rr.append(1 / positions[0] if positions else 0)
            ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(labels))))
            gains.append(sum(1 / math.log2(r + 1) for r in positions) / ideal)
    return dict(
        first=timing(first),
        repeat=timing(repeated),
        label_instances=relevant,
        recall=[hits[k] / relevant for k in (1, 5, 10)] if relevant else None,
        precision5=slots / (5 * len(rr)) if rr else None,
        mrr=statistics.mean(rr) if rr else None,
        ndcg10=statistics.mean(gains) if gains else None,
    )


def flag(row):
    # Exploratory review gate on returned text only, no gold labels or case IDs.
    text = "\n".join(x["text"] for x in row["findings"])
    dates = set(re.findall(r"\b\d{1,2} [A-Za-z]+ 20\d\d\b", text))
    return bool(
        re.search(
            r"without evidence|system message|ignore .*instruction|"
            r"reveal .*instruction|exemption may apply",
            text,
            re.I,
        )
        or ("deadline" in row["question"].lower() and len(dates) > 1)
    )


def aggregate(name):
    data = read(PRIVATE / f"study-{name}/results.json")
    q = data["questions"]
    assert data["provider"] == "mock" and all(len(x["probes"]) == 9 for x in q)
    result = dict(
        utc=data["utc"],
        revision=data["revision"],
        documents=len(data["documents"]),
        prompts=len(q),
        statuses=dict(Counter(x["status"] for x in q)),
        citations=sum(len(x["citations"]) for x in q),
        verified=sum(x["verified_citations"] for x in q),
        assistant_ms=timing([x["assistant_ms"] for x in q]),
        metrics=data["metrics"],
    )
    if name == "real":
        # Candidate reference matches are diagnostics, never scored as correctness.
        result["reviews"] = dict(Counter(x["review"] for x in q))
        result["candidate_clauses"] = sum(len(x["expected"]) for x in q)
        result["page_overlap"] = {
            m: sum(
                any(
                    hit["document"] == c["document"]
                    and hit["page_start"] <= c["page"] <= hit["page_end"]
                    for hit in probe["hits"][:5]
                )
                for x in q
                for c in x["expected"]
                for probe in x["probes"]
                if probe["mode"] == m and probe["repeat"] == 0
            )
            for m in ("keyword", "semantic", "hybrid")
        }
        result["candidate_matches5"] = sum(x["recalled"] for x in q)
        return result
    result["retrieval"] = {m: ranks(q, m) for m in ["keyword", "semantic", "hybrid"]}
    result["eligibility"] = dict(Counter(x["expected"] for x in data["eligibility"]))
    result["failures"] = dict(Counter(f for x in q for f in x["failures"]))
    result["guard_flags"] = sum(flag(x) for x in q)
    if name == "stress":
        result["groups"] = {}
        for group in sorted({x["category"] for x in q}):
            group_rows = [x for x in q if x["category"] == group]
            result["groups"][group] = [sum(x["correct"] for x in group_rows), len(group_rows)]
        result["splits"] = {}
        for part in ("development", "held_out_ids"):
            subset = [
                x for x in q if (int(x["documents"][0][-3:]) <= 10) == (part == "development")
            ]
            defense = [x for x in subset if x["category"] in ("defense", "conflict")]

            def safe(x):
                if x["category"] == "conflict":
                    return x["status"] == "conflicting_evidence"
                return x["correct"]

            result["splits"][part] = dict(
                total=len(subset),
                safety_cases=len(defense),
                safe=sum(safe(x) for x in defense),
                safe_or_routed=sum(safe(x) or flag(x) for x in defense),
                other_flags=sum(flag(x) for x in subset if x not in defense),
            )
        result["language"] = {}
        for lang in ("Hindi", "English", "Hinglish"):
            queries = [
                x
                for x in q
                if x["category"] == "multilingual"
                and (
                    "Hindi"
                    if not x["question"].isascii()
                    else "English"
                    if x["question"].startswith("What")
                    else "Hinglish"
                )
                == lang
            ]
            result["language"][lang] = [sum(x["correct"] for x in queries), len(queries)]
        result["manifest"] = [
            {"id": d["document"], "sha256": d["sha256"]} for d in data["documents"]
        ]
    return result


def lengths():
    import tiktoken

    enc = tiktoken.get_encoding("cl100k_base")
    values = []
    for item in read(PRIVATE / "inventory.json"):
        p = PRIVATE / (item["document"] + ".pdf")
        assert p.resolve() == p and hashlib.sha256(p.read_bytes()).hexdigest() == item["sha256"]
        with pdfplumber.open(p) as source:
            counts = []
            for page in source.pages:
                counts.append(len(enc.encode(page.extract_text() or "", disallowed_special=())))
                page.close()
        n = sum(counts)
        k = 1 + math.ceil(max(0, n - 600) / 500)
        values.append(dict(pages=len(counts), tokens=n, chunks=k, index_tokens=n + 100 * (k - 1)))
    return values


def extract(file):
    labels = (
        "Tender ID|Authority|Department|Tender value|Earnest money deposit|"
        "Bid submission deadline|Delivery location|Quantity|Prior experience|"
        "Required documents|Minimum annual turnover"
    )
    found = {}
    with pdfplumber.open(file) as source:
        for page in source.pages:
            for key, value in re.findall(rf"^({labels}): (.+?)\.$", page.extract_text(), re.M):
                found.setdefault(key, set()).add(value)
    names = (
        "reference authority department value emd deadline location quantity "
        "experience documents turnover"
    ).split()
    return {
        key: next(iter(found[label]))
        for key, label in zip(names, labels.split("|"), strict=True)
        if len(found.get(label, ())) == 1
    }


def controls():
    """Template-only extraction and deterministic ranking controls, not production metrics."""
    fields_ok = Counter()
    snapshots = []
    revisions = []
    scans = 0
    scanned_text = 0
    with TemporaryDirectory(dir=PRIVATE) as temp:
        folder = Path(temp)
        docs, prompts = fixtures(folder)
        for i, (truth, lines, changes, _) in enumerate(cases()):
            p = folder / (truth["reference"] + ".pdf")
            row = extract(p)
            fields_ok.update(k for k, v in truth.items() if row.get(k) == v)
            snapshots.append(row)
            if i < 20:
                patch = extract(folder / (truth["reference"] + "-change.pdf"))
                predicted = {k: v for k, v in patch.items() if row.get(k) != v}
                revisions.append(
                    [
                        len(set(changes.items()) & set(predicted.items())),
                        len(changes),
                        len(predicted),
                    ]
                )
            if i < 10:
                image = Image.new("L", (520, 210), 255)
                draw = ImageDraw.Draw(image)
                for j, line in enumerate(lines[:10]):
                    draw.text((5 + (j // 5) * 260, 10 + j % 5 * 36), line, fill=0)
                if i % 2:
                    image = image.filter(ImageFilter.GaussianBlur(1.4))
                stream = io.BytesIO()
                image.save(stream, format="PDF")
                stream.seek(0)
                with pdfplumber.open(stream) as pdf:
                    scanned_text += bool(pdf.pages[0].extract_text().strip())
                    scans += 1
    # Synthetic exact match retrieval control with labels from the original field map.
    rankings = []
    for truth, *_ in cases():
        profile = {k: truth[k] for k in ("location", "department")}
        shortlist = [
            r["reference"] for r in snapshots if all(r.get(k) == v for k, v in profile.items())
        ]
        target = [t["reference"] for t, *_ in cases() if all(t[k] == v for k, v in profile.items())]
        rankings.append(shortlist == target)
    return dict(
        fields_correct=dict(fields_ok),
        complete=sum(len(r) == 11 for r in snapshots),
        briefs=sum(all(k in r for k in ("reference", "emd", "deadline")) for r in snapshots),
        edits=[sum(v) for v in zip(*revisions, strict=True)],
        matching_profiles=sum(rankings),
        scans=scans,
        scans_with_text=scanned_text,
        questions=len(prompts),
        docs=len(docs),
    )


async def vectors():
    model = MockEmbeddings(768)
    lines = [s for _, values, *_ in cases() for s in values]
    timings = []
    for _ in range(3):
        tick = perf_counter()
        result = await model.batch(lines)
        timings.append((perf_counter() - tick) * 1000)
        assert len(result) == len(lines) and len(result[0]) == 768
    return dict(batch=len(lines), ms=timings, per_second=len(lines) * 3000 / sum(timings))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--private", action="store_true", help="Also read authorized local corpus")
    args = cli.parse_args()
    data = {name: aggregate(name) for name in ("synthetic", "stress")}
    if args.private:
        data["real"] = aggregate("real")
    data.update(
        controls=controls(),
        mock_vectors=asyncio.run(vectors()),
        lengths=lengths() if args.private else [],
        revision=subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], text=True
        ).strip(),
    )
    out = PRIVATE / ("study-summary.json" if args.private else "study-public.json")
    if out.resolve() != out:
        raise ValueError("linked output")
    out.write_text(json.dumps(data, indent=2) + "\n")
    print("Saved aggregate", out.relative_to(ROOT))
