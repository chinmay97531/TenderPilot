import { describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { ApiError, apiFailure, createApiClient } from '@/lib/api-client';

const client = createApiClient('https://example.test/api/v1');
const ready = z.object({ status: z.literal('ready') });

describe('API client', () => {
  it('preserves the versioned base path and validates a response', async () => {
    const fetch = vi.fn().mockResolvedValue(Response.json({ status: 'ready' }));
    vi.stubGlobal('fetch', fetch);

    await expect(client('ready', ready)).resolves.toEqual({ status: 'ready' });
    expect(fetch.mock.calls[0][0].href).toBe('https://example.test/api/v1/ready');
  });

  it('preserves the error status and request ID without showing server details', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          Response.json(
            { detail: 'private internal details' },
            { status: 503, headers: { 'X-Request-ID': 'request-1' } },
          ),
        ),
    );

    await expect(client('ready', ready)).rejects.toMatchObject({
      message: 'The API returned an error.',
      status: 503,
      requestId: 'request-1',
    });
  });

  it('rejects malformed or schema-invalid success responses', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response('malformed'))
      .mockResolvedValueOnce(Response.json({ status: 'unknown' }));
    vi.stubGlobal('fetch', fetch);

    await expect(client('ready', ready)).rejects.toThrow('invalid response');
    await expect(client('ready', ready)).rejects.toThrow('invalid response');
  });

  it('reports network failures as API errors without a status code', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network issue')));
    await expect(client('ready', ready)).rejects.toMatchObject({
      message: 'Could not reach the API.',
      status: null,
    });
  });
});

it('passes cancellation through to the public request', async () => {
  const abort = new AbortController();
  const fetch = vi.fn(
    (_url: URL, options: RequestInit) =>
      new Promise((_resolve, reject) => {
        options.signal?.addEventListener('abort', () => reject(options.signal?.reason), {
          once: true,
        });
      }),
  );
  vi.stubGlobal('fetch', fetch);
  const request = client('ready', ready, abort.signal);
  const rejection = expect(request).rejects.toMatchObject({ name: 'AbortError' });
  abort.abort();
  await rejection;
  expect(fetch.mock.calls[0][1]).toMatchObject({ cache: 'no-store', credentials: 'omit' });
});

it('provides distinct, safe messages for access, timeout, and contract errors', () => {
  const fallback = 'Catalog unavailable';
  expect(apiFailure(new ApiError('private response', 401), fallback)).toContain('Sign-in');
  expect(apiFailure(new ApiError('private response', 403), fallback)).toContain('permission');
  expect(apiFailure(new ApiError('socket detail', null, null, 'timeout'), fallback)).toContain(
    'too long',
  );
  expect(
    apiFailure(new ApiError('invalid payload', 200, null, 'invalid-response'), fallback),
  ).toContain('unexpected response');
});
