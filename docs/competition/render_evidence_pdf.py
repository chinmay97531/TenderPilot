#!/usr/bin/env python3
"""Render evidence-pack.md to a print-friendly HTML, then optionally to PDF via Chrome."""

from __future__ import annotations

import html
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MD = ROOT / "evidence-pack.md"
HTML_OUT = ROOT / "Codex-Evidence-Pack.html"
PDF_OUT = ROOT / "Codex-Evidence-Pack.pdf"


def inline(text: str) -> str:
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        lambda m: f'<img alt="{html.escape(m.group(1))}" src="{html.escape(m.group(2))}" />',
        text,
    )
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2))}">{html.escape(m.group(1))}</a>',
        text,
    )
    text = re.sub(r"\*\*([^*]+)\*\*", lambda m: f"<strong>{html.escape(m.group(1))}</strong>", text)
    text = re.sub(r"`([^`]+)`", lambda m: f"<code>{html.escape(m.group(1))}</code>", text)
    return text


def render(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    in_code = False
    para: list[str] = []
    i = 0

    def flush() -> None:
        nonlocal para
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para = []

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                lang = line[3:].strip()
                out.append(f'<pre><code class="language-{html.escape(lang)}">')
                in_code = True
            i += 1
            continue
        if in_code:
            out.append(html.escape(line) + "\n")
            i += 1
            continue
        if line.strip() == "---":
            flush()
            out.append("<hr/>")
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*[-: ]+\|", lines[i + 1]):
            flush()
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"^\|\s*[-: ]+\|", lines[i]):
                    cells = [c.strip() for c in lines[i].strip("|").split("|")]
                    rows.append(cells)
                i += 1
            out.append("<table>")
            for ridx, row in enumerate(rows):
                tag = "th" if ridx == 0 else "td"
                out.append(
                    "<tr>"
                    + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in row)
                    + "</tr>"
                )
            out.append("</table>")
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if re.match(r"^[-*]\s+", line):
            flush()
            out.append("<ul>")
            while i < len(lines) and re.match(r"^[-*]\s+", lines[i]):
                out.append("<li>" + inline(re.sub(r"^[-*]\s+", "", lines[i])) + "</li>")
                i += 1
            out.append("</ul>")
            continue
        if re.match(r"^\d+\.\s+", line):
            flush()
            out.append("<ol>")
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i]):
                out.append("<li>" + inline(re.sub(r"^\d+\.\s+", "", lines[i])) + "</li>")
                i += 1
            out.append("</ol>")
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        para.append(inline(line))
        i += 1
    flush()
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


CSS = """
@page { size: A4; margin: 16mm; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
       font-size: 10.5pt; line-height: 1.45; color: #111; }
h1 { font-size: 20pt; margin-top: 0; }
h2 { font-size: 14pt; border-bottom: 1px solid #ddd; padding-bottom: 4px; margin-top: 22px; page-break-after: avoid; }
h3 { font-size: 12pt; margin-top: 16px; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 10px 0 16px; font-size: 9.5pt; page-break-inside: avoid; }
th, td { border: 1px solid #ccc; padding: 5px 7px; vertical-align: top; text-align: left; }
th { background: #f3f5f8; }
img { max-width: 100%; height: auto; border: 1px solid #e5e7eb; margin: 8px 0; }
code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 8.5pt; }
pre { background: #f6f8fa; padding: 10px; overflow-x: auto; border-radius: 6px; }
a { color: #1d4ed8; text-decoration: none; }
hr { border: none; border-top: 1px solid #ddd; margin: 18px 0; }
ul, ol { padding-left: 1.2rem; }
"""


def chrome_candidates() -> list[Path]:
    return [
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
        Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    ]


def main() -> None:
    body = render(MD.read_text())
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>TenderPilot Codex Evidence Pack</title>
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
"""
    HTML_OUT.write_text(doc)
    print(f"wrote {HTML_OUT}")

    browser = next((p for p in chrome_candidates() if p.exists()), None)
    if browser is None:
        print("no Chrome/Brave found; HTML only")
        return

    # file:// URL for local assets
    url = HTML_OUT.resolve().as_uri()
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_OUT}",
        url,
    ]
    print("running", " ".join(cmd[:3]), "...")
    subprocess.run(cmd, check=False, capture_output=True, text=True)
    if PDF_OUT.exists():
        print(f"wrote {PDF_OUT} ({PDF_OUT.stat().st_size} bytes)")
    else:
        print("PDF not produced")


if __name__ == "__main__":
    main()
