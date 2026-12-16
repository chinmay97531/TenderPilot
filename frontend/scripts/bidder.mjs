// Browser contract test. Simulates reviewed API responses, never an account or provider call.
import assert from 'node:assert/strict';

export async function verifyBidder(browser, base, audit) {
  const tender = '243e9398-74d2-4f12-8951-668ee8dd3eb9';
  const path = '/tenders/' + tender + '/preparation/eligibility';
  const page = await browser.newPage({ viewport: { width: 360, height: 800 } });
  assert.equal(new URL(base).hostname, '127.0.0.1');
  // Exercise the client-only account screen in an isolated fake session.
  // No real credential is used and all account calls terminate in this fixture.
  await page.context().addCookies([{ name: 'tp_access', value: 'synthetic-fixture', url: base }]);
  page.setDefaultTimeout(10000);
  const coverage = {
    identified: 1,
    verified: 1,
    pending: 0,
    rejected: 0,
    complete: true,
    conflicts: 0,
  };
  let response;
  await page.route('**/api/workspace/**', (route) => {
    const endpoint = new URL(route.request().url()).pathname;
    if (endpoint === '/api/workspace/auth/me')
      return route.fulfill({
        json: {
          id: tender,
          full_name: 'Synthetic Bidder',
          email: 'bidder@example.test',
          account_type: 'individual',
          verified_at: null,
        },
      });
    if (endpoint === '/api/workspace/notifications/unread-count')
      return route.fulfill({ json: { unread: 0 } });
    if (endpoint !== '/api/workspace' + path) return route.fulfill({ status: 404 });
    return route.fulfill({
      json:
        route.request().method() === 'POST'
          ? response
          : {
              open: true,
              profile: {
                name: null,
                structure: 'individual',
                version: 1,
                completed_sections: 1,
                available_sections: 7,
              },
              review: { stale: false, stage: 'reviewed', coverage, contents: { items: [] } },
              assessment: null,
            },
    });
  });
  for (const [overall, status, declared, title] of [
    ['potentially_eligible', 'satisfied', '4', 'Potentially eligible, subject to verification'],
    ['requirements_not_met', 'not_satisfied', '2', 'Requirements not satisfied'],
    ['manual_review_required', 'source_conflict', null, 'Manual review required'],
    ['more_information_required', 'information_required', null, 'Insufficient information'],
  ]) {
    response = {
      id: tender,
      created_at: '2030-01-01T00:00:00Z',
      stale: false,
      snapshot: {
        coverage,
        first_time_bidder: true,
        result: {
          overall,
          explanation: 'Synthetic comparison',
          findings: [
            {
              id: 'experience',
              title: 'Experience',
              status,
              declared,
              required: '3 years',
              classification: 'mandatory',
              explanation: 'Synthetic reviewed clause',
              exemption: null,
              next_action: 'Confirm the current clause.',
              evidence: [
                {
                  title: 'Sample schedule',
                  page: 2,
                  quote: 'Minimum experience of three years.',
                  url:
                    '/development/tenders/' +
                    tender +
                    '/documents/' +
                    tender +
                    '/' +
                    tender +
                    '?page=2',
                },
              ],
            },
          ],
        },
      },
    };
    await page.goto(base + path);
    await page.getByRole('button', { name: 'Run assessment' }).click();
    await page.getByRole('heading', { name: title }).waitFor();
    if (audit) await audit(page, 'Can I Bid ' + title);
    await page.getByText('Supporting clause').click();
    await page.getByText('Minimum experience of three years.').waitFor();
    assert.equal(
      await page.getByRole('link', { name: 'Sample schedule · Page 2' }).getAttribute('href'),
      '/tenders/' + tender + '/documents/' + tender + '/' + tender + '?page=2',
    );
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
      false,
    );
  }
  await page.close();
  console.log('Reviewed eligibility browser contract passed for four synthetic outcomes');
}
