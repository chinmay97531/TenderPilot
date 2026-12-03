import { expect, it } from 'vitest';
import { parseApiBaseUrl } from '@/lib/env';

it('normalizes the public API base URL', () => {
  expect(parseApiBaseUrl('https://example.test/api/v1/')).toBe('https://example.test/api/v1');
});

it.each([undefined, '/api/v1', 'ftp://example.test', 'https://user:pass@example.test'])(
  'rejects invalid configuration %s',
  (value) => {
    expect(() => parseApiBaseUrl(value)).toThrow('NEXT_PUBLIC_API_BASE_URL');
  },
);
