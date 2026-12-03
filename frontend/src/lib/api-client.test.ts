import { describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { createApiClient } from '@/lib/api-client';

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
