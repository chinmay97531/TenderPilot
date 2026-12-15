// Capture fresh-context and same-context reloads, serially against a warm loopback server.
import { mkdir, writeFile } from 'node:fs/promises';
import assert from 'node:assert/strict';

export async function measure(browser, base, scratch) {
  const metrics = { fresh: [], reload: [] };
  assert.equal(new URL(base).hostname, '127.0.0.1');
  for (let i = 0; i < 20; i++) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    for (const kind of ['fresh', 'reload']) {
      const response = kind === 'fresh' ? await page.goto(base + '/demo') : await page.reload();
      assert.equal(response.status(), 200);
      await page.getByRole('heading', { name: 'Choose a sample bidder' }).waitFor();
      await page.locator('[aria-label="Dark theme"][aria-pressed=true]').waitFor();
      const ms = await page.evaluate(
        () => performance.getEntriesByType('navigation')[0].loadEventEnd,
      );
      assert(ms > 0);
      metrics[kind].push(Math.round(ms * 10) / 10);
    }
    await page.close();
  }
  await mkdir(scratch, { recursive: true });
  await writeFile(
    scratch + '/navigation.json',
    JSON.stringify({ chromium: browser.version(), load_ms: metrics }, null, 2) + '\n',
  );
}
