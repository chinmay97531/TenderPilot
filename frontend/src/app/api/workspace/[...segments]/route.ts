import type { NextRequest } from 'next/server';
import { demoAccess, demoDisabled } from '@/lib/development-auth';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';

export const maxDuration = 90;

type Context = RouteContext<'/api/workspace/[...segments]'>;
const uuid = '[a-fA-F0-9-]{36}';
const routes: ReadonlyArray<[RegExp, string[]]> = [
  [
    /^auth\/(register|login|logout|refresh|change-password|forgot-password|reset-password|verify-email|resend-verification)$/,
    ['POST'],
  ],
  [/^auth\/google\/(status|start|callback)$/, ['GET']],
  [/^auth\/google\/link$/, ['POST']],
  [/^assistant\/(status|sources)$/, ['GET']],
  [
    new RegExp('^assistant/sources/' + uuid + '(?:/' + uuid + '/' + uuid + '(?:/download)?)?$'),
    ['GET'],
  ],
  [/^assistant\/conversations$/, ['GET', 'POST']],
  [new RegExp('^assistant/conversations/' + uuid + '$'), ['PATCH', 'DELETE']],
  [new RegExp('^assistant/conversations/' + uuid + '/messages$'), ['GET', 'POST']],
  [/^account\/avatar\/image$/, ['GET']],
  [/^account\/avatar$/, ['GET', 'PUT', 'DELETE']],
  [/^account\/avatar\/restore-google$/, ['POST']],
  [/^auth\/me$/, ['GET', 'PATCH', 'DELETE']],
  [/^auth\/sessions$/, ['GET']],
  [new RegExp('^auth/sessions/' + uuid + '$'), ['DELETE']],
  [new RegExp('^tenders/' + uuid + '/preparation$'), ['GET', 'POST']],
  [new RegExp('^tenders/' + uuid + '/preparation/eligibility$'), ['GET', 'POST']],
  [new RegExp('^tenders/' + uuid + '/preparation/eligibility/history$'), ['GET']],
  [new RegExp('^tenders/' + uuid + '/preparation/' + uuid + '$'), ['GET', 'PATCH', 'DELETE']],
  [new RegExp('^tenders/' + uuid + '/preparation/' + uuid + '/(history|report)$'), ['GET']],
  [/^business-profile$/, ['GET', 'PUT', 'DELETE']],
  [/^(account-dashboard|recommendations|saved-tenders|saved-searches|notifications)$/, ['GET']],
  [/^saved-searches$/, ['POST']],
  [/^notification-preferences$/, ['GET', 'PUT']],
  [/^notifications\/unread-count$/, ['GET']],
  [/^notifications\/read$/, ['POST']],
  [new RegExp('^notifications/' + uuid + '/read$'), ['POST']],
  [new RegExp('^saved-searches/' + uuid + '$'), ['PATCH', 'DELETE']],
  [new RegExp('^viewed-tenders/' + uuid + '$'), ['PUT']],
  [new RegExp('^saved-tenders/' + uuid + '$'), ['GET', 'PUT', 'DELETE']],
  [new RegExp('^tenders/' + uuid + '/eligibility$'), ['GET', 'POST']],
  [new RegExp('^tenders/' + uuid + '/eligibility/history$'), ['GET']],
  [new RegExp('^tenders/' + uuid + '/eligibility/' + uuid + '/checklist/[a-f0-9]{32}$'), ['PATCH']],
];
const noStore = { 'Cache-Control': 'private, no-store' };
const maxBytes = 128 * 1024;
const requestIdPattern = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;

function sameOrigin(origin: string | null, host: string | null) {
  return host !== null && (origin === 'https://' + host || origin === 'http://' + host);
}

async function readBody(request: Request, limit: number) {
  if (!request.body) return undefined;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let length = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    length += value.byteLength;
    if (length > limit) {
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
  const demo = demoDisabled() ? null : demoAccess(request.headers);
  if (!demoDisabled() && (!demo || base !== 'http://demo-backend:8000/api/v1')) {
    return new Response(null, { status: 404, headers: noStore });
  }
  const avatar = path === 'account/avatar';
  const avatarUpload = avatar && request.method === 'PUT';
  const avatarImage = path === 'account/avatar/image';
  const googleLink = path === 'auth/google/link' || path === 'account/avatar/restore-google';
  const googleFlow = path === 'auth/google/start' || path === 'auth/google/callback';
  if (
    (path.startsWith('auth/google/') ||
      path.startsWith('assistant/') ||
      path.startsWith('account/avatar')) &&
    !demoDisabled()
  ) {
    return new Response(null, { status: 404, headers: noStore });
  }
  const target = new URL((demo ? 'demo/' : '') + path, base + '/');
  const fields = googleFlow
    ? path.endsWith('/start')
      ? ['next']
      : ['state', 'code', 'error']
    : ['offset', 'assessment_id', 'sort', 'status', 'limit', 'q', 'page', 'version'];
  if (path.startsWith('assistant/sources/') && path.endsWith('/download')) fields.push('inline');
  for (const key of fields) {
    const value = request.nextUrl.searchParams.get(key);
    if (value && value.length <= (googleFlow ? 2048 : 120)) target.searchParams.set(key, value);
  }
  const headers = new Headers({ Accept: avatarImage ? 'image/webp' : 'application/json' });
  if (demo) headers.set('Authorization', 'Bearer ' + demo.apiToken);
  const requestId = request.headers.get('X-Request-ID');
  if (requestId && requestIdPattern.test(requestId)) headers.set('X-Request-ID', requestId);
  const names = googleFlow
    ? ['tp_access', 'tp_refresh', 'tp_google_state']
    : ['tp_access', 'tp_refresh'];
  const cookie = names.flatMap((name) => {
    const value = request.cookies.get(name)?.value;
    return value && /^[a-zA-Z0-9._-]{1,2048}$/.test(value) ? [name + '=' + value] : [];
  });
  if (cookie.length) headers.set('Cookie', cookie.join('; '));
  if (origin) headers.set('Origin', origin);
  if (site) headers.set('Sec-Fetch-Site', site);
  const stream =
    request.method === 'POST' && path.startsWith('assistant/') && path.endsWith('/messages');
  try {
    // Browser cropping keeps this request comfortably under hosted function body limits.
    const body = await readBody(request, avatarUpload ? 5 * 1024 * 1024 : maxBytes);
    if (body) {
      const mediaType = request.headers.get('Content-Type')?.split(';')[0]?.trim().toLowerCase();
      const accepted = avatarUpload
        ? ['image/jpeg', 'image/png', 'image/webp'].includes(mediaType ?? '')
        : mediaType === 'application/json';
      if (!accepted || !mediaType) {
        return new Response(null, { status: 415, headers: noStore });
      }
      headers.set('Content-Type', mediaType);
    }
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      redirect: googleFlow ? 'manual' : 'error',
      cache: 'no-store',
      signal: AbortSignal.any([
        request.signal,
        AbortSignal.timeout(
          stream ? 90_000 : avatarUpload || path === 'auth/google/callback' ? 45_000 : 12_000,
        ),
      ]),
    });
    const upstreamType = upstream.headers.get('Content-Type');
    if (avatarImage && upstream.ok && upstreamType !== 'image/webp') {
      return new Response(null, { status: 502, headers: noStore });
    }
    const outgoing = new Headers({
      ...noStore,
      'Content-Type':
        avatarImage && upstream.ok
          ? 'image/webp'
          : stream && upstreamType?.startsWith('text/event-stream')
            ? 'text/event-stream; charset=utf-8'
            : 'application/json',
      'X-Content-Type-Options': 'nosniff',
    });
    if (stream) outgoing.set('X-Accel-Buffering', 'no');
    const upstreamId = upstream.headers.get('X-Request-ID');
    if (upstreamId && requestIdPattern.test(upstreamId)) outgoing.set('X-Request-ID', upstreamId);
    const assistantState = upstream.headers.get('X-TenderPilot-Assistant-State');
    if (assistantState === 'disabled' || assistantState === 'provider_not_configured') {
      outgoing.set('X-TenderPilot-Assistant-State', assistantState);
    }
    if (googleFlow) {
      outgoing.set('Referrer-Policy', 'no-referrer');
      const location = upstream.headers.get('Location');
      if (upstream.status >= 300 && upstream.status < 400) {
        const valid =
          location &&
          (path.endsWith('/start')
            ? location.startsWith('https://accounts.google.com/o/oauth2/v2/auth?')
            : location.startsWith('/') &&
              new URL(location, 'https://tenderpilot.invalid').origin ===
                'https://tenderpilot.invalid');
        if (!valid || !location) return new Response(null, { status: 502, headers: noStore });
        outgoing.set('Location', location);
      }
    }
    for (const value of upstream.headers.getSetCookie()) {
      if (
        /^tp_(access|refresh)=/.test(value) ||
        ((googleFlow || googleLink) && /^tp_google_state=/.test(value))
      )
        outgoing.append('Set-Cookie', value);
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
