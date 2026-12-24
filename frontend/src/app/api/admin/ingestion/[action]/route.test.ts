import { NextRequest } from 'next/server';
import { beforeEach, expect, test, vi } from 'vitest';

vi.mock('@/lib/development-auth', () => ({
  demoDisabled: () => true,
}));

vi.mock('@/lib/env', () => ({
  parseApiBaseUrl: (value: string) => value.replace(/\/$/, ''),
  publicEnv: { apiBaseUrl: 'https://api.example/api/v1' },
}));

import { GET, POST } from './route';

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () => new Response(JSON.stringify({ execution_mode: 'serverless' }), { status: 200 }),
    ),
  );
});

test('status proxies authenticated cookies upstream', async () => {
  const request = new NextRequest('http://localhost:3000/api/admin/ingestion/status', {
    headers: { cookie: 'tp_access=token.here; tp_refresh=refresh.here' },
  });
  const response = await GET(request, {
    params: Promise.resolve({ action: 'status' }),
  });
  expect(response.status).toBe(200);
  expect(fetch).toHaveBeenCalledWith(expect.any(URL), expect.objectContaining({ method: 'GET' }));
  const target = vi.mocked(fetch).mock.calls[0][0] as URL;
  expect(target.href).toBe('https://api.example/api/v1/admin/ingestion/status');
});

test('run rejects cross-site posts', async () => {
  const request = new NextRequest('http://localhost:3000/api/admin/ingestion/run', {
    method: 'POST',
    headers: {
      Host: 'localhost:3000',
      Origin: 'https://evil.example',
      'Sec-Fetch-Site': 'cross-site',
    },
  });
  const response = await POST(request, {
    params: Promise.resolve({ action: 'run' }),
  });
  expect(response.status).toBe(403);
});

test('embed proxies same-origin posts upstream', async () => {
  const request = new NextRequest('http://localhost:3000/api/admin/ingestion/embed', {
    method: 'POST',
    headers: {
      Host: 'localhost:3000',
      Origin: 'http://localhost:3000',
      'Sec-Fetch-Site': 'same-origin',
      cookie: 'tp_access=token.here',
    },
  });
  const response = await POST(request, {
    params: Promise.resolve({ action: 'embed' }),
  });
  expect(response.status).toBe(200);
  const target = vi.mocked(fetch).mock.calls.at(-1)?.[0] as URL;
  expect(target.href).toBe('https://api.example/api/v1/admin/ingestion/embed');
});

test('operator controls proxy same-origin posts upstream', async () => {
  for (const action of ['pause-embeddings', 'resume-embeddings', 'resume-gem'] as const) {
    const request = new NextRequest(`http://localhost:3000/api/admin/ingestion/${action}`, {
      method: 'POST',
      headers: {
        Host: 'localhost:3000',
        Origin: 'http://localhost:3000',
        'Sec-Fetch-Site': 'same-origin',
        cookie: 'tp_access=token.here',
      },
    });
    const response = await POST(request, {
      params: Promise.resolve({ action }),
    });
    expect(response.status).toBe(200);
    const target = vi.mocked(fetch).mock.calls.at(-1)?.[0] as URL;
    expect(target.href).toBe(`https://api.example/api/v1/admin/ingestion/${action}`);
  }
});
test('document repair controls proxy same-origin posts upstream', async () => {
  for (const action of ['retry', 'backfill'] as const) {
    const request = new NextRequest(`http://localhost:3000/api/admin/ingestion/${action}`, {
      method: 'POST',
      headers: {
        Host: 'localhost:3000',
        Origin: 'http://localhost:3000',
        'Sec-Fetch-Site': 'same-origin',
        cookie: 'tp_access=token.here',
      },
    });
    const response = await POST(request, {
      params: Promise.resolve({ action }),
    });
    expect(response.status).toBe(200);
    const foreign = new NextRequest(request.url, {
      method: 'POST',
      headers: { Host: 'localhost:3000', Origin: 'https://example.org' },
    });
    expect((await POST(foreign, { params: Promise.resolve({ action }) })).status).toBe(403);
    const target = vi.mocked(fetch).mock.calls.at(-1)?.[0] as URL;
    expect(target.href).toBe(`https://api.example/api/v1/admin/ingestion/documents/${action}`);
  }
});

test('GeM resume rejects GET and foreign origins before contacting the backend', async () => {
  const url = 'http://localhost:3000/api/admin/ingestion/resume-gem';
  const params = Promise.resolve({ action: 'resume-gem' });
  expect((await GET(new NextRequest(url), { params })).status).toBe(405);
  const request = new NextRequest(url, {
    method: 'POST',
    headers: { Host: 'localhost:3000', Origin: 'https://other.example' },
  });
  expect((await POST(request, { params })).status).toBe(403);
  expect(fetch).not.toHaveBeenCalled();
});
