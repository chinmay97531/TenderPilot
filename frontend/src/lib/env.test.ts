import { expect, it } from 'vitest';
import { parseApiBaseUrl, parsePublicApiBaseUrl } from '@/lib/env';

it('normalizes the public API base URL', () => {
  expect(parseApiBaseUrl('https://example.test/api/v1/')).toBe('https://example.test/api/v1');
});

it.each([undefined, '/api/v1', 'ftp://example.test', 'https://user:pass@example.test'])(
  'rejects invalid configuration %s',
  (value) => {
    expect(() => parseApiBaseUrl(value)).toThrow('NEXT_PUBLIC_API_BASE_URL');
  },
);

it('allows a local production build but requires HTTPS for a hosted public API', () => {
  expect(parsePublicApiBaseUrl('http://127.0.0.1:8000/api/v1', true)).toContain('127.0.0.1');
  expect(parsePublicApiBaseUrl('https://api.example.test/api/v1', true)).toContain('https://');
  expect(() => parsePublicApiBaseUrl('http://api.example.test/api/v1', true)).toThrow('HTTPS');
});
