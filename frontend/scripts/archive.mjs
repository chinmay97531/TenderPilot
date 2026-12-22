import assert from 'node:assert/strict';

export async function verifyArchive(browser, base, audit) {
  for (const width of audit ? [390, 1440] : [1440]) {
    const theme = width === 390 ? 'light' : 'dark';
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
          errors.push('Unexpected request on anonymous routes');
          return route.abort();
        }
        return route.continue();
      });
      const page = await context.newPage();
      page.setDefaultTimeout(10000);
      page.on('pageerror', (error) => errors.push(error.message));
      const button = (name) => page.getByRole('button', { name });
      const link = (name) => page.getByRole('link', { name });
      const status = (name) => page.getByRole('heading', { name, exact: true }).waitFor();
      async function checkView(name) {
        assert(
          await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
          'Overflow in ' + label + ' ' + name,
        );
        if (audit) await audit(page, label + ' ' + name);
      }

      await page.goto(base + '/judges');
      await page.locator('[aria-label="Dark theme"][aria-pressed=true]').waitFor();
      await button(theme === 'light' ? 'Light theme' : 'Dark theme').click();
      await page.locator('html.' + theme).waitFor({ state: 'attached' });
      await status('Can I bid for this tender?');
      assert.equal(await link('Simulate an amendment').getAttribute('href'), '/demo');
      assert.equal(
        await page.getByRole('list', { name: 'Codex lifecycle' }).getByRole('link').count(),
        8,
      );
      await button(/^10k$/).press('Enter');
      await page.getByText(/P95 at 10,000 notices/).waitFor();
      await button(/^High$/).press('Space');
      await page.getByRole('button', { name: 'High', pressed: true }).waitFor();
      await page
        .locator('summary')
        .filter({ hasText: 'Architecture and reproduction' })
        .press('Enter');
      await page.getByText(/make model-eval-offline/).waitFor();
      await checkView('judges');

      await link('Try interactive demo').click();
      await page.waitForURL(base + '/real');
      await status('Not eligible');
      const notice = page.getByRole('combobox', { name: /Select a real tender/ });
      const question = page.getByRole('combobox', { name: /Choose a question/ });
      const task = page.getByRole('checkbox').first();
      const progress = page.getByRole('progressbar', { name: 'Checklist progress' });
      assert.match(
        await link(/Open corrigendum/).getAttribute('href'),
        /corrigendum.*\.pdf#page=1$/i,
      );
      await page.getByText(/4 to 11 July 2023/).waitFor();
      await question.selectOption({ label: 'What turnover is needed?' });
      const source = await link(/Read answer source/).getAttribute('href');
      assert.equal(source, (await link(/Original tender PDF/).getAttribute('href')) + '#page=17');
      await page.getByText(/Average at least ₹97,59,120/).waitFor();
      await task.check();
      assert.equal(await progress.getAttribute('value'), '1');
      await checkView('real');
      await button(/^Established MSME/).press('Enter');
      await status('Potentially eligible');
      assert.equal(await progress.getAttribute('value'), '0');
      assert.equal(await task.isChecked(), false);
      await button(/^Startup/).click();
      await status('Insufficient information');
      await button(/^Experienced supplier/).click();
      await status('Eligible');
      await task.check();
      await notice.selectOption({ index: 1 });
      await page.getByText(/No paired amendment/).waitFor();
      assert.equal(await task.isChecked(), false);
      assert.equal(await question.inputValue(), '0');
      assert.match(
        await link(/Read answer source/).getAttribute('href'),
        /Tenderdocument\.pdf#page=9$/,
      );
      await button(/^Custom business profile/).click();
      await status('Insufficient information');
      const turnover = page.getByRole('spinbutton', { name: /turnover/i });
      await turnover.fill('7374641');
      await status('Not eligible');
      await task.check();
      await turnover.fill('7374642');
      await status('Manual review required');
      assert.equal(await progress.getAttribute('value'), '0');
      await page.getByRole('combobox', { name: 'Business category' }).selectOption('MSME');
      await page.getByText(/Processing fee ₹10,000/).waitFor();
      await checkView('custom profile');

      const [download] = await Promise.all([
        page.waitForEvent('download'),
        button(/Download PDF report/).click(),
      ]);
      const chunks = [];
      for await (const chunk of await download.createReadStream()) chunks.push(chunk);
      const pdf = Buffer.concat(chunks);
      assert.equal(pdf.subarray(0, 5).toString(), '%PDF-');
      assert(pdf.subarray(-32).includes('%%EOF'));
      await button('Reset review').click();
      await status('Not eligible');
      assert.equal(await notice.inputValue(), '0');
      await button(/^Custom business profile/).click();
      assert.equal(await turnover.inputValue(), '');
      assert.equal(
        await page.getByRole('combobox', { name: 'Business category' }).inputValue(),
        'Standard',
      );
      assert.deepEqual(errors, []);
      console.log('Judges, archive and local PDF passed', label);
    } finally {
      await context.close();
    }
  }
}
