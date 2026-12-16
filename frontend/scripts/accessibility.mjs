import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const axe = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
const failures = new Set();
let scans = 0;

export async function audit(page, label) {
  if (!(await page.evaluate(() => Boolean(window.axe)))) await page.addScriptTag({ path: axe });
  const result = await page.evaluate(async () => {
    const result = await window.axe.run(document, {
      runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
      resultTypes: ['violations', 'incomplete'],
    });
    return {
      incomplete: result.incomplete.map((r) => r.id),
      violations: result.violations.map((r) => [
        r.id,
        r.nodes.map((n) => n.target.join(' ')),
        r.nodes[0].failureSummary,
      ]),
    };
  });
  scans++;
  console.log('axe', label, 'manual review', result.incomplete.join(','));
  for (const [rule, nodes, reason] of result.violations) {
    const key = rule + ' ' + nodes.slice(0, 3).join(' ');
    if (!failures.has(key)) console.log(label, key, reason);
    failures.add(key);
  }
}

export function finish() {
  console.log(scans, 'accessibility scans');
  assert.equal(failures.size, 0, 'Accessibility violations');
}
