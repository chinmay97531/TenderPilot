// A silent three-minute take. Only the two evidence cards are added to the real UI.
import { readFile } from 'node:fs/promises';
import { setTimeout as wait } from 'node:timers/promises';
import assert from 'node:assert/strict';

export async function record(browser, base, assets, scratch) {
  const read = async (file) => readFile('../docs/competition/' + file, 'utf8');
  const ledger = (await read('codex-sessions.md')).split('\n').filter((line) => /^\|\d/.test(line));
  const scores = (await read('evaluation/report.md'))
    .split('\n')
    .filter((line) =>
      /^\|(recall@5|precision@5|citation correctness|answer correctness|eligibility agreement|abstention correctness)\|/.test(
        line,
      ),
    );
  assert.equal(ledger.length, 4);
  assert.equal(scores.length, 6);
  const viewport = { width: 1440, height: 900 };
  const context = await browser.newContext({
    viewport,
    recordVideo: { dir: scratch, size: viewport },
  });
  const page = await context.newPage();
  const start = performance.now();
  async function until(seconds) {
    await wait(Math.max(0, seconds * 1000 - (performance.now() - start)));
  }
  const click = (name) =>
    page.getByRole('button', { name, exact: typeof name === 'string' }).click();
  const card = async (title, description, headers, lines, note) => {
    await page.evaluate(
      ({ title, description, headers, lines, note }) => {
        const panel = document.getElementById('recording-card') || document.createElement('aside');
        panel.id = 'recording-card';
        panel.style.cssText =
          'position:fixed;inset:0;z-index:100;background:#0b1328;color:white;padding:120px 150px;font-size:24px;line-height:1.5';
        panel.replaceChildren();
        function add(parent, tag, content, style) {
          const element = document.createElement(tag);
          element.textContent = content;
          element.style.cssText = style;
          parent.append(element);
          return element;
        }
        add(
          panel,
          'p',
          'TENDERPILOT    /    CODEX EVIDENCE    /    15 DEC 2026',
          'color:#a7baff;font-size:18px;letter-spacing:2px',
        );
        add(panel, 'h2', title, 'font-size:46px;font-weight:600;margin:20px 0');
        add(panel, 'p', description, 'color:#cbd5e1');
        const table = add(panel, 'table', '', 'width:100%;margin:30px 0');
        for (const [index, values] of [headers, ...lines].entries()) {
          const row = add(table, 'tr', '', 'border-bottom:1px solid #384565');
          for (const value of values)
            add(row, index ? 'td' : 'th', value, 'padding:9px 8px;text-align:left');
        }
        add(panel, 'p', note, 'color:#bfceff');
        document.body.append(panel);
      },
      { title, description, headers, lines, note },
    );
  };
  await page.goto(base);
  await until(9);
  await page.getByRole('link', { name: 'Try Live Demo' }).click();
  await until(18);
  await click(/First-time bidder/);
  await until(32);
  await click('Open Water pump kits');
  await until(36);
  await page.getByText('New to bidding?', { exact: true }).click();
  await until(47);
  await page.getByText('Tender terms explained', { exact: true }).click();
  await page.getByText('EMD', { exact: true }).scrollIntoViewIfNeeded();
  await until(54);
  await page.getByText('Tender terms explained', { exact: true }).click();
  await click('What is the bid deadline?');
  await until(62);
  await click('What is the EMD?');
  await until(69);
  await click('Open page 2');
  await page.getByRole('dialog').waitFor();
  await until(79);
  await page.keyboard.press('Escape');
  await click('Can I bid?');
  await until(93);
  await click('Generate checklist');
  await until(99);
  const gst = page.getByRole('checkbox', { name: 'GST registration certificate' });
  await gst.check();
  await until(105);
  await click('Simulate corrigendum');
  await until(112);
  await click('Open corrigendum');
  await until(119);
  await page.keyboard.press('Escape');
  assert(await gst.isChecked());
  await until(125);
  await card(
    'From a misleading count to a tested fix',
    'GeM start dates were excluded from the publication filter. The dashboard now separates first imports from public observation time.',
    ['UTC', 'Recorded task', 'Model', 'Effort'],
    ledger.map((line) => line.split('|').slice(1, 5)),
    'Source · codex-sessions.md · Recorded thread settings for this work only.',
  );
  await until(140);
  await card(
    'Keeping recommendations current',
    'A changed document can invalidate a saved assessment even when the public listing stays the same.',
    ['Check', 'Finding'],
    [
      ['Initial benchmark', 'A broad bypass disabled recommendation caching.'],
      ['Correction', 'Validate reviewed releases together before cache reuse.'],
      ['Regression test', 'Change the source and check the prior assessment.'],
    ],
    'Source · backend/app/eligibility/recommendations.py and test_phase8_accounts.py',
  );
  await until(150);
  await card(
    'Five synthetic PDFs · mock providers',
    '49 factual questions, 5 unanswerable questions and 52 eligibility scenarios.',
    ['Offline benchmark', 'Result'],
    scores.map((line) => line.split('|').slice(1, 3)),
    'Source · evaluation/report.md · Extract and page checks only. Real documents and participant testing are pending.',
  );
  await until(170);
  await page.locator('#recording-card').evaluate((element) => element.remove());
  await until(180);
  const video = page.video();
  await context.close();
  await video.saveAs(assets + '/three-minute-tour.webm');
}
