import assert from 'node:assert/strict';

// Exercise the account UI and Next route guard against an isolated, synthetic HTTP contract.
export async function verifyWorkspace(browser, base, audit) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 900 },
    reducedMotion: 'reduce',
  });
  try {
    const page = await context.newPage();
    await page.clock.setFixedTime(new Date('2026-12-10T00:00:00Z'));
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    const user = {
      id: 'fixture',
      full_name: 'Example Bidder',
      email: 'example@example.test',
      account_type: 'owner',
      verified_at: null,
    };
    const tender = {
      id: '8d78761e-205e-4226-b682-6f7314b20a12',
      title: 'Solar panels',
      organization: 'Example buyer',
      reference_number: 'EXAMPLE',
      category: 'Energy',
      source_name: 'Example',
      closes_at: '2026-12-10T01:00:00Z',
      status: 'active',
    };
    const notice = {
      id: tender.id,
      type: 'deadline',
      created_at: '2026-12-10T00:00:00Z',
      title: 'Example deadline',
      message: tender.title,
      read_at: null,
    };
    let saved = false,
      logout = false;
    await context.addCookies([{ name: 'tp_access', value: 'fictional', url: base }]);
    await page.route('**/api/workspace/**', async (r) => {
      const req = r.request(),
        path = new URL(req.url()).pathname.split('/api/workspace/')[1];
      const json = (body) => r.fulfill({ json: body });
      if (path === 'auth/me') return json(user);
      if (path === 'account/avatar')
        return json({ user_id: user.id, source: null, url: null, storage_available: false });
      if (path === 'business-profile') return json({ data: { business: { name: 'Example' } } });
      if (path === 'notifications/unread-count') return json({ unread: Number(!notice.read_at) });
      if (path === 'notifications') return json([notice]);
      if (path === 'notifications/read' && req.method() === 'POST') {
        notice.read_at = '2026-12-10T00:00:00Z';
        return json({ unread: 0 });
      }
      if (path === 'recommendations')
        return json([{ tender, kind: 'relevant', reasons: ['Category match'], relevance: '.6' }]);
      if (path === 'saved-tenders')
        return json(
          saved
            ? [
                {
                  tender,
                  saved_at: notice.created_at,
                  eligibility: 'not_assessed',
                  preparation: 'none',
                },
              ]
            : [],
        );
      if (path === 'saved-tenders/' + tender.id) {
        saved = req.method() === 'PUT';
        return json({});
      }
      if (path === 'auth/logout' && req.method() === 'POST') {
        if (!logout) {
          logout = true;
          return r.fulfill({ status: 503 });
        }
        await context.clearCookies();
        return json({});
      }
      return r.fulfill({ status: 404 });
    });
    const button = (name) => page.getByRole('button', { name, exact: typeof name === 'string' });
    await page.goto(base + '/account/recommendations');
    await button(/Save tender · Solar/).click();
    await button(/Remove saved tender · Solar/).waitFor();
    assert(saved);
    await audit(page, 'Mobile recommendations');
    await button('Menu').click();
    await page.getByRole('link', { name: 'Upcoming deadlines', exact: true }).click();
    await button('Calendar').click();
    await page.locator('.month button:enabled').first().waitFor();
    await audit(page, 'Mobile calendar');
    await page.goBack();
    await button(/Remove saved tender · Solar/).click();
    await button(/Save tender · Solar/).waitFor();
    assert(!saved);
    await button(/Notifications, 1 unread/).click();
    await button('Mark all as read').click();
    await page.getByText('Notifications · 0 unread').waitFor();
    await page.keyboard.press('Escape');
    await button(/Account menu for/).click();
    await button('Sign out').click();
    await page
      .getByRole('dialog')
      .getByRole('alert')
      .filter({ hasText: /Sign-out could not be confirmed/ })
      .waitFor();
    assert(page.url().includes('/account/recommendations'));
    await button('Sign out').click();
    await page.waitForURL('**/sign-in');
    await page.goto(base + '/account/deadlines');
    assert(page.url().includes('/sign-in?next='));
    assert.deepEqual(errors, []);
    console.log('Synthetic account navigation, persistence and logout passed');
  } finally {
    await context.close();
  }
}
