import type { NextRequest } from 'next/server';
import { demoDisabled } from '@/lib/development-auth';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';

export const maxDuration = 300;

type Context = { params: Promise<{ action: string }> };
const noStore = { 'Cache-Control': 'private, no-store' };
const actions = new Set([
  'status',
  'backfill',
  'fetch',
  'retry',
  'run',
  'embed',
  'pause-embeddings',
  'resume-embeddings',
  'resume-gem',
]);

function sameOrigin(origin: string | null, host: string | null) {
  return host !== null && (origin === 'https://' + host || origin === 'http://' + host);
}

export async function GET(request: NextRequest, context: Context) {
  return bridge(request, context, 'GET');
}

export async function POST(request: NextRequest, context: Context) {
  return bridge(request, context, 'POST');
}

async function bridge(request: NextRequest, context: Context, method: 'GET' | 'POST') {
  const action = (await context.params).action;
  if (!actions.has(action)) return new Response(null, { status: 404, headers: noStore });
  if (method === 'GET' && action !== 'status') {
    return new Response(null, { status: 405, headers: noStore });
  }
  if (method === 'POST' && action === 'status') {
    return new Response(null, { status: 405, headers: noStore });
  }
  if (method === 'POST') {
    const origin = request.headers.get('Origin');
    const site = request.headers.get('Sec-Fetch-Site');
    if (!sameOrigin(origin, request.headers.get('Host')) || (site && site !== 'same-origin')) {
      return new Response(null, { status: 403, headers: noStore });
    }
  }
  if (!demoDisabled()) {
    return new Response(null, { status: 404, headers: noStore });
  }
  const configured = process.env.API_INTERNAL_BASE_URL;
  const base = configured ? parseApiBaseUrl(configured) : publicEnv.apiBaseUrl;
  const endpoint =
    action === 'retry' || action === 'backfill' || action === 'fetch'
      ? 'documents/' + action
      : action;
  const target = new URL('admin/ingestion/' + endpoint, base + '/');
  const headers = new Headers({ Accept: 'application/json' });
  const cookie = ['tp_access', 'tp_refresh'].flatMap((name) => {
    const value = request.cookies.get(name)?.value;
    return value && /^[a-zA-Z0-9._-]{1,2048}$/.test(value) ? [name + '=' + value] : [];
  });
  if (cookie.length) headers.set('Cookie', cookie.join('; '));
  const origin = request.headers.get('Origin');
  const site = request.headers.get('Sec-Fetch-Site');
  if (origin) headers.set('Origin', origin);
  if (site) headers.set('Sec-Fetch-Site', site);
  try {
    const upstream = await fetch(target, {
      method,
      headers,
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(290_000)]),
    });
    const outgoing = new Headers({
      ...noStore,
      'Content-Type': 'application/json',
      'X-Content-Type-Options': 'nosniff',
    });
    return new Response(upstream.body, { status: upstream.status, headers: outgoing });
  } catch {
    return new Response(null, { status: 502, headers: noStore });
  }
}
