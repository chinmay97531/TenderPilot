// Render the checked Markdown locally. No fonts, styles or resources fetched online.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(
  new URL("../../frontend/package.json", import.meta.url),
);
const load = async (id) =>
  (await import(pathToFileURL(require.resolve(id)).href)).default;
const Markdown = await load("react-markdown");
const gfm = await load("remark-gfm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { chromium } = require("playwright");
const report = "docs/competition/model-evaluation";
const svg = readFileSync("docs/competition/evaluation/model-study.svg", "utf8");
const heat = readFileSync(
  "docs/competition/evaluation/model-comparison.svg",
  "utf8",
);
const base =
  "https://github.com/chinmay97531/TenderPilot/blob/main/docs/competition/";
const sections = readFileSync(report + ".md", "utf8").split(/\n(?=## )/);
const pages = sections.map((text, i) => {
  const body = renderToStaticMarkup(
    createElement(Markdown, { remarkPlugins: [gfm] }, text),
  )
    .replace(/<link [^>]+>/g, "")
    .replace(/<img [^>]+>/, (tag) =>
      tag.includes("model-study.svg") ? svg : heat,
    )
    .replace(
      /href="([^"]+)"/g,
      (_, link) =>
        'href="' +
        new URL(
          link.startsWith("#") ? "model-evaluation.md" + link : link,
          base,
        ).href +
        '"',
    );
  return `<section><header>TenderPilot <span>Engineering study &nbsp; / &nbsp; December 2026</span></header>
    <main>${body}</main><footer>OPENAI MODEL EVALUATION &nbsp; / &nbsp; CODEX
    <span>${String(i + 1).padStart(2, "0")} &nbsp; / &nbsp; ${sections.length}</span></footer></section>`;
});
const css = `
@page { size: A4; margin: 0 }
* { box-sizing: border-box }
body { margin:0; font:15px/1.46 Arial,sans-serif; color:#23384c }
section { width:210mm; height:296mm; position:relative; padding:13mm 14mm; break-after:page }
section:last-child { break-after:auto }
header, footer { font-weight:bold; color:#07675f; border-bottom:2px solid; padding-bottom:10px }
header span, footer { font-size:11px; letter-spacing:1px; text-transform:uppercase }
span { float:right }
footer { position:absolute; bottom:10mm; left:14mm; right:14mm; color:#445769;
  border-top:1px solid #cadadf; border-bottom:none; padding:9px 0 0 }
main { display:flow-root; overflow-wrap:anywhere }
h1,h2 { color:#102b46; font-size:1.88em; letter-spacing:-.035em; line-height:1.12; margin:1em 0 .7em }
h1 { font-size:2.42em; max-width:16em }
strong { color:#102b46 }
a { color:#006962; text-decoration:underline }
svg { display:block; width:100% }
blockquote, pre { background:#edf7f6; margin:1em 0; padding:.4em 1em; border-left:4px solid #09786c }
pre { font-size:.85em; padding:1.2em; white-space:pre-wrap }
code { font-family:monospace; font-size:.92em }
table { border-collapse:collapse; width:100%; font-size:.84em; line-height:1.34; font-variant-numeric:tabular-nums }
th, td { padding:.56em .5em; text-align:left; vertical-align:top; border-bottom:1px solid #dae2e9; overflow-wrap:normal }
th { background:#15354f; color:white }
tr:nth-child(even) { background:#f1f6f9 }
`;
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.route("**/*", (route) => route.abort());
  await page.emulateMedia({ media: "print" });
  await page.setContent(`<!doctype html><html lang="en"><title>TenderPilot | Model evaluation</title>
    <style>${css}</style><body>${pages.join("")}</body></html>`);
  const sizes = await page.evaluate(() =>
    Array.from(document.querySelectorAll("section"), (section, i) => {
      const main = section.querySelector("main");
      const end = section.querySelector("footer").getBoundingClientRect().top;
      for (let size = 15; size >= 12; size -= 0.25) {
        main.style.fontSize = size + "px";
        if (
          main.getBoundingClientRect().bottom < end - 9 &&
          main.scrollWidth <= main.clientWidth + 1
        )
          return size;
      }
      throw new Error("Overflow on page " + (i + 1));
    }),
  );
  console.log("Checked print layout, body sizes (px)", sizes);
  await page.pdf({
    path: report + ".pdf",
    printBackground: true,
    preferCSSPageSize: true,
    tagged: true,
    outline: true,
  });
} finally {
  await browser.close();
}
