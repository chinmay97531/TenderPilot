import { developmentConnection } from '@/features/tenders/catalog-api';

export async function POST(request: Request) {
  const host = request.headers.get('host');
  const origin = request.headers.get('origin');
  const site = request.headers.get('sec-fetch-site');
  const matchingOrigin = origin === `http://${host}` || origin === `https://${host}`;
  // The protected page uses no-referrer, which can give a form POST an opaque Origin.
  const opaqueSameOrigin = (origin === null || origin === 'null') && site === 'same-origin';
  if (!host || (site && site !== 'same-origin') || (!matchingOrigin && !opaqueSameOrigin)) {
    return new Response(null, { status: 403 });
  }
  const { address, token, scope } = await developmentConnection();
  if (scope !== 'development') return new Response(null, { status: 404 });
  let queued = false;
  try {
    const upstream = await fetch(address + '/development/document-acquisition-retry', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token },
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(10_000),
    });
    queued = upstream.ok;
  } catch {
    // Keep upstream details private and report the failed request on the operator page.
  }
  return new Response(null, {
    status: 303,
    headers: {
      Location: '/development/ingestion?retry=' + (queued ? 'queued' : 'failed'),
      'Cache-Control': 'private, no-store',
    },
  });
}
