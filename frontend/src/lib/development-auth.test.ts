import { afterEach, expect, it, vi } from 'vitest';
import { checkDevelopmentAccess, demoAccess, protectedCatalogAccess } from './development-auth';

const token = 'a'.repeat(64);
const basic = 'Basic ' + Buffer.from('tenderpilot:' + token).toString('base64');
afterEach(() => vi.unstubAllEnvs());

it('gates the local catalog on the host, credential, and request origin', () => {
  const headers = new Headers({ Host: '127.0.0.1:3000' });
  expect(checkDevelopmentAccess(headers, null)).toBe(404);
  expect(checkDevelopmentAccess(headers, token)).toBe(401);
  headers.set('Authorization', basic);
  expect(checkDevelopmentAccess(headers, token)).toBe(200);
  headers.set('Sec-Fetch-Site', 'cross-site');
  expect(checkDevelopmentAccess(headers, token)).toBe(403);
  headers.set('Host', 'external.example');
  expect(checkDevelopmentAccess(headers, token)).toBe(404);
});

it('requires explicit runtime demo mode, the exact HTTPS authority, and gateway identity', () => {
  const host = 'judge.example:8443';
  const gateway = 'b'.repeat(64);
  vi.stubEnv('DEMO_HOST', host);
  vi.stubEnv('DEMO_GATEWAY_TOKEN', gateway);
  vi.stubEnv('DEMO_API_TOKEN', token);
  vi.stubEnv('DEMO_ENABLED', '0');
  const headers = new Headers({ host, authorization: basic, 'x-forwarded-proto': 'https' });
  headers.set('x-tenderpilot-demo-gateway', gateway);
  expect(demoAccess(headers)).toBeNull();
  vi.stubEnv('DEMO_ENABLED', '1');
  expect(demoAccess(headers)).toEqual({ apiToken: token, host });
  headers.set('x-forwarded-proto', 'http');
  expect(protectedCatalogAccess(headers)).toBe(404);
  headers.set('x-forwarded-proto', 'https');
  headers.set('host', 'other.example');
  headers.set('x-forwarded-host', host);
  expect(protectedCatalogAccess(headers)).toBe(404);
  headers.set('host', host);
  headers.delete('x-tenderpilot-demo-gateway');
  expect(protectedCatalogAccess(headers)).toBe(404);
});
