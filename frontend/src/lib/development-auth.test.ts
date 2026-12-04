import { expect, it } from 'vitest';
import { checkDevelopmentAccess } from './development-auth';

const token = 'a'.repeat(64);
const basic = 'Basic ' + Buffer.from('tenderpilot:' + token).toString('base64');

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
