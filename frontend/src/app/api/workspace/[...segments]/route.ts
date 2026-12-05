import type { NextRequest } from 'next/server';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';

type Context = RouteContext<'/api/workspace/[...segments]'>;
const uuid = '[a-fA-F0-9-]{36}';
const routes: ReadonlyArray<[RegExp, string[]]> = [
  [
    /^auth\/(register|login|logout|refresh|change-password|forgot-password|reset-password|verify-email|resend-verification)$/,
    ['POST'],
  ],
  [/^auth\/me$/, ['GET', 'PATCH', 'DELETE']],
  [/^auth\/sessions$/, ['GET']],
  [new RegExp('^auth/sessions/' + uuid + '$'), ['DELETE']],
  [/^business-profile$/, ['GET', 'PUT', 'DELETE']],
  [/^(account-dashboard|recommendations|saved-tenders|saved-searches|notifications)$/, ['GET']],
  [/^saved-searches$/, ['POST']],
  [/^notification-preferences$/, ['GET', 'PUT']],
  [/^notifications\/unread-count$/, ['GET']],
  [/^notifications\/read$/, ['POST']],
  [new RegExp('^notifications/' + uuid + '/read$'), ['POST']],
  [new RegExp('^saved-searches/' + uuid + '$'), ['PATCH', 'DELETE']],
  [new RegExp('^saved-tenders/' + uuid + '$'), ['GET', 'PUT', 'DELETE']],
  [new RegExp('^tenders/' + uuid + '/eligibility$'), ['GET', 'POST']],
  [new RegExp('^tenders/' + uuid + '/eligibility/history$'), ['GET']],
  [new RegExp('^tenders/' + uuid + '/eligibility/' + uuid + '/checklist/[a-f0-9]{32}$'), ['PATCH']],
];
const noStore = { 'Cache-Control': 'private, no-store' };
const maxBytes = 128 * 1024;

function sameOrigin(origin: string | null, host: string | null) {
  return host !== null && (origin === 'https://' + host || origin === 'http://' + host);
}

async function readBody(request: Request) {
  if (!request.body) return undefined;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let length = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    length += value.byteLength;
    if (length > maxBytes) {
      await reader.cancel();
      throw new Error('body_too_large');
    }
    chunks.push(value);
  }
  if (length === 0) return undefined;
  const result = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) {
    result.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return result;
}

async function bridge(request: NextRequest, context: Context) {
  const path = (await context.params).segments.join('/');
  if (
    !routes.some(([pattern, methods]) => pattern.test(path) && methods.includes(request.method))
  ) {
    return new Response(null, { status: 404, headers: noStore });
  }
  const origin = request.headers.get('Origin');
  const site = request.headers.get('Sec-Fetch-Site');
  if (
    request.method !== 'GET' &&
    (!sameOrigin(origin, request.headers.get('Host')) || (site && site !== 'same-origin'))
  ) {
    return new Response(null, { status: 403, headers: noStore });
  }

  const configured = process.env.API_INTERNAL_BASE_URL;
  const base = configured ? parseApiBaseUrl(configured) : publicEnv.apiBaseUrl;
  const target = new URL(path, base + '/');
  for (const key of ['offset', 'assessment_id', 'sort', 'status', 'limit']) {
    const value = request.nextUrl.searchParams.get(key);
    if (value && value.length < 80) target.searchParams.set(key, value);
  }
  const headers = new Headers({ Accept: 'application/json' });
  const cookie = ['tp_access', 'tp_refresh'].flatMap((name) => {
    const value = request.cookies.get(name)?.value;
    return value && /^[a-zA-Z0-9._-]{1,2048}$/.test(value) ? [name + '=' + value] : [];
  });
  if (cookie.length) headers.set('Cookie', cookie.join('; '));
  if (origin) headers.set('Origin', origin);
  if (site) headers.set('Sec-Fetch-Site', site);
  try {
    const body = await readBody(request);
    if (body) {
      const mediaType = request.headers.get('Content-Type')?.split(';')[0]?.trim().toLowerCase();
      if (mediaType !== 'application/json') {
        return new Response(null, { status: 415, headers: noStore });
      }
      headers.set('Content-Type', mediaType);
    }
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      redirect: 'error',
      cache: 'no-store',
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(12_000)]),
    });
    const outgoing = new Headers({ ...noStore, 'Content-Type': 'application/json' });
    for (const value of upstream.headers.getSetCookie()) {
      if (/^tp_(access|refresh)=/.test(value)) outgoing.append('Set-Cookie', value);
    }
    const retry = upstream.headers.get('Retry-After');
    if (retry) outgoing.set('Retry-After', retry);
    return new Response(upstream.body, { status: upstream.status, headers: outgoing });
  } catch (error) {
    return new Response(null, {
      status: error instanceof Error && error.message === 'body_too_large' ? 413 : 502,
      headers: noStore,
    });
  }
}

export const GET = bridge;
export const POST = bridge;
export const PUT = bridge;
export const PATCH = bridge;
export const DELETE = bridge;
