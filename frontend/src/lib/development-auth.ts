import { timingSafeEqual } from 'node:crypto';

const loopbackHost = /^(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?$/;

const hexSecret = /^[a-f0-9]{64}$/;
const exactHost =
  /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?::[1-9][0-9]{0,4})?$/;

export function demoDisabled() {
  const flag = process.env.DEMO_ENABLED;
  return flag === undefined || flag === '' || flag === '0';
}

export function demoAccess(headers: Pick<Headers, 'get'>) {
  const host = process.env.DEMO_HOST;
  const gateway = process.env.DEMO_GATEWAY_TOKEN;
  const apiToken = process.env.DEMO_API_TOKEN;
  if (
    process.env.DEMO_ENABLED !== '1' ||
    !host ||
    !exactHost.test(host) ||
    host !== headers.get('host') ||
    headers.get('x-forwarded-proto') !== 'https' ||
    !gateway ||
    !hexSecret.test(gateway) ||
    !apiToken ||
    !hexSecret.test(apiToken) ||
    gateway === apiToken
  )
    return null;

  const supplied = headers.get('x-tenderpilot-demo-gateway');
  if (!supplied || !hexSecret.test(supplied)) return null;
  return timingSafeEqual(Buffer.from(gateway), Buffer.from(supplied)) ? { apiToken, host } : null;
}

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

export function protectedCatalogAccess(headers: Pick<Headers, 'get'>) {
  return demoDisabled()
    ? checkDevelopmentAccess(headers, localCatalogToken())
    : demoAccess(headers)
      ? 200
      : 404;
}
