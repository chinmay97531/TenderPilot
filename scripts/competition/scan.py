"""Send one approved local field-study page to an offline, read-only OCR container."""

import argparse
import hashlib
import json
import os
import subprocess

from field import private, sources

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("document", help="Identifier in field-sources.json")
    parser.add_argument("page", type=int)
    args = parser.parse_args()
    source = next((s for s in sources() if s["document"] == args.document), None)
    if not source or not 1 <= args.page <= 1000:
        parser.error("Select a known field-study source and a positive PDF page.")
    path = private(args.document + ".pdf")
    if path.stat().st_size > 20 * 1024**2:
        parser.error("PDF exceeds local review limit.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        parser.error("Unexpected document version.")
    target = private(f"{args.document}-p{args.page}-ocr.json")
    if target.exists():
        parser.error("Existing private draft preserved.")
    command = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=40",
        "--memory=768m",
        "--cpus=1",
        "--ulimit",
        "cpu=40:45",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=32m",
        "tenderpilot-scan:local",
        str(args.page),
    ]
    run = subprocess.run(command, input=data, check=True, timeout=60, stdout=subprocess.PIPE)
    result = json.loads(run.stdout)
    if (
        result["sha256"] != source["sha256"]
        or result["page"] != args.page
        or result["review"] != "candidate"
    ):
        parser.error("Unexpected OCR result.")
    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(
            {**result, "document": args.document, "source_url": source["source_url"]},
            output,
            indent=2,
        )
    print("Private draft for manual review. Characters:", len(result["text"]))
