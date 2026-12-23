// Run from frontend after a production build. Only synthetic browser contexts are recorded.
import assert from 'node:assert/strict';
import { createServer } from 'node:net';
import { once } from 'node:events';
import { spawn } from 'node:child_process';
import { setTimeout as wait } from 'node:timers/promises';
import { mkdir, cp } from 'node:fs/promises';
import { audit, finish } from './accessibility.mjs';
import { chromium, firefox, webkit } from 'playwright';
import { measure } from './measure.mjs';
import { record } from './record.mjs';
import { verifyArchive } from './archive.mjs';
import { verifyTerminal } from './terminal.mjs';
import { verifyWorkspace } from './workspace.mjs';
import { verifyBidder } from './bidder.mjs';

const extended = process.argv.includes('--extended');
const capture = process.argv.includes('--capture');
const assets = '../docs/competition/demo/assets';
const scratch = '../.verification/judge-tour';
const probe = createServer();
probe.listen(0, '127.0.0.1');
await once(probe, 'listening');
const port = probe.address().port;
probe.close();
await once(probe, 'close');
const base = 'http://127.0.0.1:' + port;
const widths = [360, 390, 768, 1024, 1440, 1920];
await cp('.next/static', '.next/standalone/.next/static', { recursive: true });
await cp('public', '.next/standalone/public', { recursive: true });
const server = spawn(process.execPath, ['.next/standalone/server.js'], {
  stdio: ['ignore', 'pipe', 'inherit'],
  env: {
    ...process.env,
    PORT: String(port),
    HOSTNAME: '127.0.0.1',
    DEMO_ENABLED: '0',
    NEXT_TELEMETRY_DISABLED: '1',
    API_INTERNAL_BASE_URL: 'http://127.0.0.1:1/api/v1',
  },
});

async function walk(browser, width, theme, index) {
  const record = capture && width === 1440 && theme === 'dark';
  const viewport = { width, height: 900 };
  const context = await browser.newContext({
    viewport,
    reducedMotion: 'reduce',
    ...(record ? { recordVideo: { dir: scratch, size: viewport } } : {}),
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  const errors = [];
  const scan = async (name) => {
    if (extended)
      await audit(page, browser.browserType().name() + ' ' + width + ' ' + theme + ' ' + name);
  };
  page.on('pageerror', (e) => errors.push(e.message));
  const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' });
  const click = async (name) => button(name).click();
  const snap = async (name) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
    assert(!overflow, 'Overflow at ' + width + ' on ' + name);
    if (capture && (record || (width === 390 && theme === 'light'))) {
      await page.screenshot({
        path: assets + '/' + name + '-' + width + '.png',
        fullPage: true,
        animations: 'disabled',
      });
      if (record) await wait(2000);
    }
  };
  const personas = [/First-time bidder/, /Established MSME/, /Startup with limited experience/];
  const states = [/Insufficient information/, /Potentially eligible/, /Requirements not satisfied/];
  if (!record) {
    await page.goto(base);
    if (extended) {
      await page.goto(base + '/tenders');
      await page.getByRole('heading', { name: 'Explore tenders', exact: true }).first().waitFor();
      if (width < 1024) {
        await button('Menu').press('Enter');
        await page.getByRole('navigation', { name: 'Mobile navigation' }).waitFor();
        await scan('navigation');
        await page.keyboard.press('Escape');
        await page.getByRole('dialog').waitFor({ state: 'hidden' });
      }
      await scan('catalog');
      await page.goto(base);
      await page.getByRole('link', { name: 'Try Live Demo' }).waitFor();
      await scan('home');
    }
    await snap('home');
    await page.getByRole('link', { name: 'Try Live Demo' }).click();
    await page.waitForURL(base + '/demo');
  } else await page.goto(base + '/demo');
  await page.locator('[aria-label="Dark theme"][aria-pressed=true]').waitFor();
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.origin !== base || request.method() !== 'GET' || url.pathname.includes('/api/'))
      errors.push('Unexpected demo request');
  });
  await click(theme === 'dark' ? 'Dark theme' : 'Light theme');
  await page.locator('html.' + theme).waitFor({ state: 'attached' });
  await page.mouse.move(0, 0);
  assert.equal(
    await button('Reset demo').evaluate((el) => getComputedStyle(el).transitionProperty),
    'none',
    'Reduced motion must switch text and background colors together',
  );
  await page.waitForFunction(() => {
    const reset = Array.from(document.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Reset demo'),
    );
    return (
      reset &&
      getComputedStyle(reset).backgroundColor ===
        getComputedStyle(document.querySelector('[role="group"][aria-label="Color theme"]'))
          .backgroundColor
    );
  });
  await snap('bidder');
  await scan('bidder');
  assert(await page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches));
  await button(personas[index]).press('Enter');
  await page.getByRole('heading', { name: 'Two supply opportunities' }).waitFor();
  await snap('discovery');
  await click('Open Water pump kits');
  if (extended) {
    await page.getByText('New to bidding?', { exact: true }).click();
    await page.getByText('Tender terms explained', { exact: true }).click();
    await scan('guide');
  }
  await click('What is the bid deadline?');
  await page.getByText(/No deadline appears/).waitFor();
  await click('What is the EMD?');
  await snap('answer');
  const open = button('Open page 2');
  await open.press('Enter');
  const dialog = page.getByRole('dialog');
  assert.match(await dialog.innerText(), /INR 50,000/);
  assert.match(await dialog.innerText(), /current Udyam proof/);
  await snap('citation');
  assert(await dialog.evaluate((el) => el.contains(document.activeElement)));
  await scan('citation');
  await page.keyboard.press('Escape');
  await dialog.waitFor({ state: 'hidden' });
  await page.waitForFunction(() => document.activeElement?.textContent?.includes('Open page 2'));
  await click('Can I bid?');
  await page.getByRole('heading', { name: states[index] }).waitFor();
  await snap('assessment');
  await click('Generate checklist');
  const gst = page.getByRole('checkbox', { name: 'GST registration certificate' });
  await gst.check();
  await snap('checklist');
  await click('Simulate corrigendum');
  await page
    .getByText(
      index === 2
        ? /Updated result · Requirements not satisfied/
        : /Updated result · Manual review required/,
    )
    .waitFor();
  assert(await gst.isChecked());
  assert(!(await page.getByRole('checkbox', { name: /packaging declaration/ }).isChecked()));
  await snap('impact');
  await scan('impact');
  await click('Open corrigendum');
  assert.match(await dialog.innerText(), /signed reusable-packaging declaration/);
  await page.keyboard.press('Escape');
  await click('Reset demo');
  await page.getByRole('heading', { name: 'Choose a sample bidder' }).waitFor();
  await click(personas[2]);
  await click('Open Water pump kits · School lot');
  await click('Can I bid?');
  await page.getByRole('heading', { name: /Potentially eligible/ }).waitFor();
  await click('Generate checklist');
  assert(!(await gst.isChecked()));
  await page.reload();
  await page.getByRole('heading', { name: 'Choose a sample bidder' }).waitFor();
  assert.deepEqual(errors, []);
  const video = page.video();
  await context.close();
  if (record) await video.saveAs(assets + '/walkthrough.webm');
  console.log(width, theme, 'passed');
}
let browser;
try {
  if (capture) await mkdir(assets, { recursive: true });
  // Never treat a response from an unrelated loopback process as a passing build.
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error('Demo server startup timed out')), 20000);
    server.once('error', reject);
    server.once('exit', () => {
      clearTimeout(timeout);
      reject(new Error('Demo server exited'));
    });
    server.stdout.on('data', (chunk) => {
      if (chunk.toString().includes('Ready in')) {
        clearTimeout(timeout);
        resolve();
      }
    });
  });
  assert((await fetch(base + '/demo')).ok);
  if (extended) {
    for (const engine of [chromium, firefox, webkit]) {
      browser = await engine.launch();
      console.log(engine.name(), browser.version());
      await verifyArchive(browser, base, audit);
      await verifyTerminal(browser, base, audit);
      await verifyBidder(browser, base, audit);
      await verifyWorkspace(browser, base, audit);
      for (const [i, width] of [390, 1440, 768].entries())
        await walk(browser, width, i === 1 ? 'dark' : 'light', i);
      await browser.close();
    }
    finish();
  } else {
    browser = await chromium.launch();
    if (process.argv.includes('--measure')) {
      await measure(browser, base, scratch);
    } else if (process.argv.includes('--record')) {
      await mkdir(scratch, { recursive: true });
      await record(browser, base, scratch);
    } else {
      await verifyArchive(browser, base);
      await verifyBidder(browser, base);
      const timer = await browser.newPage();
      await timer.clock.install();
      await timer.goto(base + '/demo');
      await timer.locator('[aria-label="Dark theme"][aria-pressed=true]').waitFor();
      await timer.getByRole('button', { name: /First-time bidder/ }).click();
      await timer.getByRole('heading', { name: 'Two supply opportunities' }).waitFor();
      await timer.clock.fastForward(15 * 60 * 1000);
      await timer.getByRole('heading', { name: 'Choose a sample bidder' }).waitFor();
      await timer.close();
      for (const theme of ['dark', 'light']) {
        for (const [i, width] of widths.entries()) {
          await walk(browser, width, theme, (i + 2) % 3);
        }
      }
    }
  }
} finally {
  await browser?.close();
  server.kill();
}
