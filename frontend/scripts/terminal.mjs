import assert from 'node:assert/strict';

export async function verifyTerminal(browser, base, audit) {
  for (const [width, theme] of [
    [390, 'light'],
    [1440, 'dark'],
  ]) {
    const label = [browser.browserType().name(), width, theme].join(' ');
    const context = await browser.newContext({
      viewport: { width, height: 900 },
      reducedMotion: 'reduce',
      acceptDownloads: true,
    });
    try {
      const errors = [];
      await context.route('**/*', (route) => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== base || request.method() !== 'GET' || url.pathname.startsWith('/api/')) {
          errors.push('Unexpected request during local tour');
          return route.abort();
        }
        return route.continue();
      });
      const page = await context.newPage();
      page.setDefaultTimeout(10000);
      page.on('pageerror', (error) => errors.push(error.message));
      const button = (name) => page.getByRole('button', { name, exact: true });
      const link = (name) => page.getByRole('link', { name, exact: true });
      async function scan(stage) {
        assert(
          await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
          'Overflow in ' + label + ' ' + stage,
        );
        await audit(page, label + ' ' + stage);
      }
      await page.goto(base + '/judge');
      await page.locator('[aria-label="Dark theme"][aria-pressed=true]').waitFor();
      await button(theme === 'light' ? 'Light theme' : 'Dark theme').click();
      await page.locator('html.' + theme).waitFor({ state: 'attached' });
      await scan('discover');
      const search = page.getByRole('searchbox', { name: 'Search the archive' });
      await search.fill('Find water pump tenders suitable for a first-time small business');
      assert.equal(await link('water pump sample').getAttribute('href'), '/demo');
      assert(await button('Next').isDisabled());
      await button('Annual repairs').click();
      await button('Next').press('Enter');
      await page.getByText('Archived analysis ready').waitFor();
      const original = await link('Original PDF').getAttribute('href');
      assert.match(original, /^https:\/\/iitk\.ac\.in\/.+AMCRetenderZone56\.pdf$/);
      await scan('analyze');
      await button('Next').click();
      const profile = page.getByRole('combobox', { name: 'Sample bidder' });
      await profile.selectOption('msme');
      await page.getByText(/Potentially eligible/).waitFor();
      await page.locator('summary').filter({ hasText: 'Annual turnover' }).press('Enter');
      await page.getByText(/declared. Minimum ₹97,59,120/).waitFor();
      await scan('qualify');
      await button('Next').click();
      await button('What turnover is needed?').press('Space');
      assert.equal(await link('Open PDF page 17').getAttribute('href'), original + '#page=17');
      assert.equal(await page.locator('iframe').count(), 0);
      await scan('verify');
      await button('Next').click();
      const task = page.getByRole('checkbox').first();
      await task.check();
      await button('Previous').click();
      await button('Prepare').click();
      assert(await task.isChecked());
      await scan('prepare');
      const [download] = await Promise.all([
        page.waitForEvent('download'),
        button('Export PDF').click(),
      ]);
      assert.equal(await download.failure(), null);
      assert.equal(download.suggestedFilename(), 'TenderPilot-composite-msme.pdf');
      await button('Next').click();
      assert.equal(await link('Explore tenders').getAttribute('href'), '/tenders');
      await scan('tour engineering');
      await button('Replay').click();
      await button('Prepare').click();
      assert(!(await task.isChecked()));
      await button('Skip to end').click();
      await link('Engineering explorer').click();
      await page.waitForURL(base + '/engineering');
      await page.getByRole('heading', { name: 'Engineering evidence', exact: true }).waitFor();
      await button('Automate').press('Enter');
      await page.getByRole('heading', { name: '08 · Automate', exact: true }).waitFor();
      await scan('engineering ledger');
      assert.deepEqual(errors, []);
      console.log('Tour and engineering explorer passed', label);
    } finally {
      await context.close();
    }
  }
}
