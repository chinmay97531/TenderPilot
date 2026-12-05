import { z } from 'zod';

const apiBaseUrlSchema = z.url({ protocol: /^https?$/ });

export function parseApiBaseUrl(value: string | undefined): string {
  const result = apiBaseUrlSchema.safeParse(value);
  if (result.success) {
    const url = new URL(result.data);
    if (!url.username && !url.password && !url.search && !url.hash) {
      return url.href.replace(/\/+$/, '');
    }
  }
  throw new Error('Set NEXT_PUBLIC_API_BASE_URL to an absolute HTTP(S) API URL.');
}

export function parsePublicApiBaseUrl(value: string | undefined, production: boolean): string {
  const parsed = parseApiBaseUrl(value);
  const url = new URL(parsed);
  if (
    production &&
    url.protocol !== 'https:' &&
    !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
  ) {
    throw new Error('NEXT_PUBLIC_API_BASE_URL must use HTTPS outside loopback.');
  }
  return parsed;
}

export const publicEnv = {
  apiBaseUrl: parsePublicApiBaseUrl(
    process.env.NEXT_PUBLIC_API_BASE_URL ??
      (process.env.NODE_ENV === 'production' ? undefined : 'http://localhost:8000/api/v1'),
    process.env.NODE_ENV === 'production',
  ),
};
