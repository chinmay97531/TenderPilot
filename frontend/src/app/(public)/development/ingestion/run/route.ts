import { developmentConnection } from '@/features/tenders/catalog-api';

export const maxDuration = 300;

export async function POST(request: Request) {
  const host = request.headers.get('host');
  const origin = request.headers.get('origin');
  const site = request.headers.get('sec-fetch-site');
  const matchingOrigin = origin === `http://${host}` || origin === `https://${host}`;
  const opaqueSameOrigin = (origin === null || origin === 'null') && site === 'same-origin';
  if (!host || (site && site !== 'same-origin') || (!matchingOrigin && !opaqueSameOrigin)) {
    return new Response(null, { status: 403 });
  }
  const { address, token, scope } = await developmentConnection();
  if (scope !== 'development') return new Response(null, { status: 404 });
  let status = 'failed';
  try {
    const upstream = await fetch(address + '/development/ingestion-run', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token },
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(290_000),
    });
    if (upstream.status === 409) status = 'busy';
    else if (upstream.ok) status = 'completed';
  } catch {
    // Keep upstream details private; the operator page reports the outcome.
  }
  return new Response(null, {
    status: 303,
    headers: {
      Location: '/development/ingestion?batch=' + status,
      'Cache-Control': 'private, no-store',
    },
  });
}
