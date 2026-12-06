import { afterEach, describe, expect, it, vi } from 'vitest';
import { POST } from './route';

vi.mock('@/features/tenders/catalog-api', () => ({
  developmentConnection: async () => ({
    address: 'http://127.0.0.1:8000/api/v1',
    token: 'synthetic',
    scope: 'development',
  }),
}));

const target = 'http://localhost:3000/development/ingestion/retry';

function request(origin: string, site: string) {
  return new Request(target, {
    method: 'POST',
    headers: { host: 'localhost:3000', origin, 'sec-fetch-site': site },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe('development document retry proxy', () => {
  it('allows a same-origin form from the no-referrer protected page', async () => {
    const upstream = vi.fn(async () => new Response('{"queued":1}', { status: 200 }));
    vi.stubGlobal('fetch', upstream);
    const response = await POST(request('null', 'same-origin'));
    expect(response.status).toBe(303);
    expect(response.headers.get('Location')).toBe('/development/ingestion?retry=queued');
    expect(upstream).toHaveBeenCalledOnce();
  });

  it('forwards pause and resume and rejects unknown actions', async () => {
    const upstream = vi.fn(async () => new Response('{"queued":0}', { status: 200 }));
    vi.stubGlobal('fetch', upstream);
    for (const [action, status] of [
      ['pause', 'paused'],
      ['resume', 'resumed'],
    ]) {
      const incoming = request('null', 'same-origin');
      const withAction = new Request(target + '?action=' + action, incoming);
      expect((await POST(withAction)).headers.get('Location')).toBe(
        '/development/ingestion?retry=' + status,
      );
    }
    const invalid = new Request(target + '?action=other', request('null', 'same-origin'));
    expect((await POST(invalid)).status).toBe(400);
    expect(upstream).toHaveBeenCalledTimes(2);
  });

  it('rejects cross-site forms and unexpected explicit origins before forwarding', async () => {
    const upstream = vi.fn();
    vi.stubGlobal('fetch', upstream);
    expect((await POST(request('null', 'cross-site'))).status).toBe(403);
    expect((await POST(request('https://other.example.invalid', 'same-origin'))).status).toBe(403);
    expect(upstream).not.toHaveBeenCalled();
  });
});
