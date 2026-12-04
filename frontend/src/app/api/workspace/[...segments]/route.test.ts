import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { POST } from './route';

const context = { params: Promise.resolve({ segments: ['auth', 'refresh'] }) };

function request(origin: string, body?: string) {
  return new NextRequest('http://localhost:3000/api/workspace/auth/refresh', {
    method: 'POST',
    headers: {
      Host: 'workspace.example.test',
      Origin: origin,
      'Sec-Fetch-Site': 'same-origin',
    },
    body,
  });
}

afterEach(() => vi.unstubAllGlobals());

describe('account API bridge', () => {
  it('accepts an empty POST from the browser-facing origin behind a proxy', async () => {
    const upstream = vi.fn().mockResolvedValue(Response.json({ ok: true }));
    vi.stubGlobal('fetch', upstream);

    const response = await POST(request('https://workspace.example.test', ''), context);

    expect(response.status).toBe(200);
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(upstream).toHaveBeenCalledOnce();
    expect(upstream.mock.calls[0]?.[1]?.body).toBeUndefined();
  });

  it('rejects a mismatched origin or a non-JSON body before contacting the API', async () => {
    const upstream = vi.fn();
    vi.stubGlobal('fetch', upstream);

    expect((await POST(request('https://different.example.test'), context)).status).toBe(403);
    expect((await POST(request('https://workspace.example.test', 'text'), context)).status).toBe(
      415,
    );
    expect(upstream).not.toHaveBeenCalled();
  });
});
