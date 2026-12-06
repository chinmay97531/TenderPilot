import { afterEach, describe, expect, it, vi } from 'vitest';
import { accountRequest, safeReturn } from './client';

afterEach(() => vi.unstubAllGlobals());

describe('account client', () => {
  it('allows return to a tender and rejects external or unrelated destinations', () => {
    const tender = '/tenders/3f4d0792-37fe-45c7-9ec4-82191d562384/eligibility';

    expect(safeReturn(tender)).toBe(tender);
    const assistant = '/assistant?tender=3f4d0792-37fe-45c7-9ec4-82191d562384';
    expect(safeReturn(assistant)).toBe(assistant);
    expect(safeReturn(assistant + '&next=//example.test')).toBe('/account/dashboard');
    expect(safeReturn('/account/settings')).toBe('/account/settings');
    expect(safeReturn('/account/notifications')).toBe('/account/notifications');
    for (const value of [
      '//example.test',
      'https://example.test',
      '/account/continue',
      '/sign-in',
      [tender],
    ]) {
      expect(safeReturn(value)).toBe('/account/dashboard');
    }
  });

  it('renews an expired account session and repeats the read with cache disabled', async () => {
    const profile = { version: 3 };
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockResolvedValueOnce(new Response(null, { status: 200 }))
      .mockResolvedValueOnce(Response.json(profile));
    vi.stubGlobal('fetch', fetch);

    await expect(accountRequest('business-profile')).resolves.toEqual(profile);
    expect(fetch.mock.calls).toEqual([
      ['/api/workspace/business-profile', { method: 'GET', cache: 'no-store' }],
      ['/api/workspace/auth/me', { cache: 'no-store' }],
      ['/api/workspace/auth/refresh', { method: 'POST', cache: 'no-store' }],
      ['/api/workspace/business-profile', { method: 'GET', cache: 'no-store' }],
    ]);
  });
});
