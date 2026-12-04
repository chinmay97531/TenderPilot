import { timingSafeEqual } from 'node:crypto';

const loopbackHost = /^(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?$/;

export function localCatalogToken() {
  const token = process.env.DEV_CATALOG_TOKEN;
  return process.env.NODE_ENV === 'development' && token && /^[a-f0-9]{64}$/.test(token)
    ? token
    : null;
}

export function checkDevelopmentAccess(headers: Pick<Headers, 'get'>, token: string | null) {
  if (!token || !loopbackHost.test(headers.get('host') ?? '')) return 404;
  if (headers.get('sec-fetch-site') === 'cross-site') return 403;
  const expected = Buffer.from('Basic ' + Buffer.from('tenderpilot:' + token).toString('base64'));
  const supplied = Buffer.from(headers.get('authorization') ?? '');
  return supplied.length === expected.length && timingSafeEqual(supplied, expected) ? 200 : 401;
}
