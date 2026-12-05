import { NextRequest } from 'next/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GET, POST } from './route';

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

  it('correlates account errors without caching and preserves only account cookies', async () => {
    const headers = new Headers({ 'X-Request-ID': 'account-test-1' });
    headers.append('Set-Cookie', 'tp_access=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax');
    headers.append('Set-Cookie', 'other=fixture; Path=/');
    const upstream = vi.fn().mockResolvedValue(new Response(null, { status: 401, headers }));
    vi.stubGlobal('fetch', upstream);
    const incoming = request('https://workspace.example.test');
    incoming.headers.set('X-Request-ID', 'account-test-1');
    incoming.cookies.set('tp_access', 'test');
    incoming.cookies.set('unrelated', 'fixture');
    const response = await POST(incoming, context);

    expect(response.status).toBe(401);
    expect(response.headers.get('X-Request-ID')).toBe('account-test-1');
    expect(response.headers.get('Cache-Control')).toBe('private, no-store');
    expect(response.headers.getSetCookie()).toEqual([expect.stringContaining('Secure; HttpOnly')]);
    expect(upstream.mock.calls[0]?.[1]?.headers.get('Cookie')).toBe('tp_access=test');
    expect(upstream.mock.calls[0]?.[1]?.headers.get('X-Request-ID')).toBe('account-test-1');
  });
});

describe('OAuth and assistant transport', () => {
  it('forwards only the Google callback state, code and session cookies', async () => {
    const upstream = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 303, headers: { Location: '/assistant' } }));
    vi.stubGlobal('fetch', upstream);
    const incoming = new NextRequest(
      'https://workspace.example.test/api/workspace/auth/google/callback?state=fixture&code=fixture&ignored=other',
      { headers: { Cookie: 'tp_google_state=fixture; outside=other' } },
    );
    const response = await GET(incoming, {
      params: Promise.resolve({ segments: ['auth', 'google', 'callback'] }),
    });
    expect(response.status).toBe(303);
    expect(response.headers.get('location')).toBe('/assistant');
    const [url, options] = upstream.mock.calls[0]!;
    expect(url.search).toBe('?state=fixture&code=fixture');
    expect(options.redirect).toBe('manual');
    expect(options.headers.get('cookie')).toBe('tp_google_state=fixture');
    expect(response.headers.get('Referrer-Policy')).toBe('no-referrer');
  });

  it('preserves the private event stream for assistant POST requests', async () => {
    const id = 'd1bd0545-dbc7-4be8-af1c-83ae6bf5895a';
    const incoming = new NextRequest(
      'https://workspace.example.test/api/workspace/assistant/conversations/' + id + '/messages',
      {
        method: 'POST',
        headers: {
          Host: 'workspace.example.test',
          Origin: 'https://workspace.example.test',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ question: 'What is the EMD?', scope: { mode: 'all' } }),
      },
    );
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response('event: progress\ndata: {}\n\n', {
          headers: { 'content-type': 'text/event-stream' },
        }),
      ),
    );
    const response = await POST(incoming, {
      params: Promise.resolve({ segments: ['assistant', 'conversations', id, 'messages'] }),
    });
    expect(response.headers.get('content-type')).toContain('text/event-stream');
    expect(response.headers.get('cache-control')).toBe('private, no-store');
    expect(await response.text()).toContain('event: progress');
  });
});
