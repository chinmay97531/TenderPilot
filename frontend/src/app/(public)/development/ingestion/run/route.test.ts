import { beforeEach, expect, test, vi } from 'vitest';

const connection = vi.hoisted(() =>
  vi.fn(async () => ({
    address: 'http://127.0.0.1:8000/api/v1',
    token: 'a'.repeat(64),
    scope: 'development' as const,
  })),
);

vi.mock('@/features/tenders/catalog-api', () => ({
  developmentConnection: connection,
}));

import { POST } from './route';

beforeEach(() => {
  connection.mockClear();
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ status: 'ok' }), { status: 200 })),
  );
});

test('rejects cross-site run requests', async () => {
  const response = await POST(
    new Request('http://127.0.0.1:3000/development/ingestion/run', {
      method: 'POST',
      headers: {
        host: '127.0.0.1:3000',
        origin: 'https://evil.example',
        'sec-fetch-site': 'cross-site',
      },
    }),
  );
  expect(response.status).toBe(403);
});

test('proxies same-origin run and redirects with completed status', async () => {
  const response = await POST(
    new Request('http://127.0.0.1:3000/development/ingestion/run', {
      method: 'POST',
      headers: {
        host: '127.0.0.1:3000',
        origin: 'http://127.0.0.1:3000',
        'sec-fetch-site': 'same-origin',
      },
    }),
  );
  expect(response.status).toBe(303);
  expect(response.headers.get('Location')).toBe('/development/ingestion?batch=completed');
  expect(fetch).toHaveBeenCalledWith(
    'http://127.0.0.1:8000/api/v1/development/ingestion-run',
    expect.objectContaining({ method: 'POST' }),
  );
});
