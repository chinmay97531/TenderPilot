"""Build a deterministic judge source kit from the local frontend only."""

import hashlib
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from evidence import ROOT, git

BASE = ROOT / "frontend"
OUT = ROOT / "local-data/competition/tenderpilot-judge.zip"
CONFIG = """.node-version package.json package-lock.json next.config.ts postcss.config.mjs
tsconfig.json vitest.config.ts vitest.setup.ts eslint.config.mjs .prettierrc.json
.prettierignore""".split()
EXT = {".ts", ".tsx", ".css", ".mjs", ".woff2", ".png", ".svg", ".ico", ".txt"}
GUIDE = """# TenderPilot judge tour

With Node 24 and npm installed, run these commands in the extracted folder.

    npm ci
    npm run dev -- --hostname 127.0.0.1

Open http://127.0.0.1:3000/judges and stop the process with Ctrl+C after the tour.
Installation requires registry access. The three tour routes work without an API or database.
The /real route applies selected archived IIT Kanpur requirements to illustrative profiles.
Open the linked PDF pages online, compare the original and extended deadline and download
your local report. The closed notices cannot accept bids. Other app routes need the backend.

For a fictional guided example use http://127.0.0.1:3000/demo.
Choose First-time bidder, open Water pump kits, ask about the EMD and inspect page 2.
Check Can I bid, generate a checklist, check GST and simulate a corrigendum.
Review the updated outcome and retained work. Reset to compare the other profiles.
"""


def build():
    if OUT.resolve() != OUT or BASE.resolve() != BASE:
        raise ValueError("Linked input or output")
    public = set(git("ls-files", "--", "frontend").splitlines())
    # Reviewed additions can be packaged before the owner stages this candidate.
    # Keep rejecting arbitrary untracked or linked files.
    public.update(
        "frontend/" + path
        for path in (
            "scripts/archive.mjs",
            "src/app/judges/page.tsx",
            "src/app/judges/page.test.tsx",
            "src/app/real/page.tsx",
            "src/features/judges/comparisons.tsx",
            "src/features/judges/snapshot.ts",
            "src/features/real/archive-review.tsx",
            "src/features/real/engine.ts",
            "src/features/real/engine.test.ts",
            "src/features/real/report.ts",
        )
    )
    files = [BASE / name for name in CONFIG]
    for name in ("public", "src", "scripts"):
        folder = BASE / name
        if folder.resolve() != folder:
            raise ValueError("Linked folder")
        for path in folder.rglob("*"):
            if path.is_symlink():
                raise ValueError("Linked source")
            if (
                path.is_file()
                and not path.name.startswith(".")
                and (path.suffix in EXT or path == BASE / "src/app/demo/samples.json")
            ):
                files.append(path)
    entries = {"README.md": GUIDE.encode()}
    for path in sorted(files):
        if path.resolve() != path or path.relative_to(ROOT).as_posix() not in public:
            raise ValueError("Linked or unreviewed judge file")
        entries[path.relative_to(BASE).as_posix()] = path.read_bytes()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(OUT, "w") as archive:
        for name, content in entries.items():
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    print(OUT.relative_to(ROOT), hashlib.sha256(OUT.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
