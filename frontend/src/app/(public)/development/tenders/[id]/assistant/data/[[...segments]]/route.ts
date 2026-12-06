import type { NextRequest } from 'next/server';
import { z } from 'zod';
import { developmentConnection } from '@/features/tenders/catalog-api';

type Context = RouteContext<'/development/tenders/[id]/assistant/data/[[...segments]]'>;
const headers = { 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff' };

async function body(request: NextRequest) {
  if (!request.body) return null;
  const input = request.body.getReader();
  const text = new TextDecoder('utf-8', { fatal: true });
  let bytes = 0;
  let content = '';
  for (;;) {
    const { value, done } = await input.read();
    if (done) return content + text.decode();
    bytes += value.length;
    if (bytes > 4096) {
      await input.cancel();
      throw new Error('Body too large');
    }
    content += text.decode(value, { stream: true });
  }
}

async function bridge(request: NextRequest, context: Context) {
  const { address, token, scope } = await developmentConnection();
  const { id, segments = [] } = await context.params;
  const [collection, conversation, suffix] = segments;
  const method = request.method;
  const eligibility =
    collection === 'eligibility' &&
    ((segments.length === 1 && ['GET', 'POST'].includes(method)) ||
      (segments.length === 2 &&
        ['history', 'requirements'].includes(conversation) &&
        method === 'GET'));
  const preparation =
    collection === 'preparation' &&
    ((segments.length === 1 && ['GET', 'POST'].includes(method)) ||
      (z.uuid().safeParse(conversation).success &&
        ((segments.length === 2 && ['GET', 'PATCH', 'DELETE'].includes(method)) ||
          (segments.length === 3 && ['report', 'history'].includes(suffix) && method === 'GET'))));
  const allowed =
    eligibility ||
    preparation ||
    (collection === 'status' && segments.length === 1 && method === 'GET') ||
    (collection === 'conversations' && segments.length === 1 && ['GET', 'POST'].includes(method)) ||
    (collection === 'conversations' &&
      z.uuid().safeParse(conversation).success &&
      ((segments.length === 2 && ['PATCH', 'DELETE'].includes(method)) ||
        (segments.length === 3 && suffix === 'messages' && ['GET', 'POST'].includes(method))));
  if (!allowed || !z.uuid().safeParse(id).success) {
    return new Response(null, { status: 404, headers });
  }
  const origin = request.headers.get('Origin');
  const host = request.headers.get('Host');
  const site = request.headers.get('Sec-Fetch-Site');
  if (
    method !== 'GET' &&
    (!host ||
      (origin !== 'https://' + host && (scope === 'demo' || origin !== 'http://' + host)) ||
      (site && site !== 'same-origin'))
  ) {
    return new Response(null, { status: 403, headers });
  }
  const access = request.cookies.get('tp_access')?.value;
  if (!access || !/^[A-Za-z0-9._-]{1,2048}$/.test(access)) {
    return new Response(null, { status: 401, headers });
  }

  let payload;
  try {
    payload = await body(request);
  } catch {
    return new Response(null, { status: 413, headers });
  }
  const target = new URL(
    address +
      '/' +
      scope +
      '/tenders/' +
      id +
      (eligibility || preparation ? '/' : '/assistant/') +
      segments.join('/'),
  );
  const assessmentId = request.nextUrl.searchParams.get('assessment_id');
  if (eligibility && z.uuid().safeParse(assessmentId).success && assessmentId)
    target.searchParams.set('assessment_id', assessmentId);
  const offset = request.nextUrl.searchParams.get('offset');
  if (offset && /^\d{1,4}$/.test(offset)) target.searchParams.set('offset', offset);
  const version = request.nextUrl.searchParams.get('version');
  if (preparation && version && /^[1-9]\d{0,8}$/.test(version)) {
    target.searchParams.set('version', version);
  }
  try {
    const upstream = await fetch(target, {
      method,
      body: payload,
      headers: {
        Authorization: 'Bearer ' + token,
        Cookie: 'tp_access=' + access,
        Accept: 'application/json, text/event-stream',
        ...(payload ? { 'Content-Type': 'application/json' } : {}),
        ...(origin ? { Origin: origin } : {}),
        ...(site ? { 'Sec-Fetch-Site': site } : {}),
      },
      redirect: 'error',
      cache: 'no-store',
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(67_000)]),
    });
    const outgoing = new Headers(headers);
    const contentType = upstream.headers.get('Content-Type');
    if (contentType?.startsWith('text/event-stream')) {
      outgoing.set('Content-Type', 'text/event-stream');
      outgoing.set('X-Accel-Buffering', 'no');
    } else if (contentType?.startsWith('application/json')) {
      outgoing.set('Content-Type', 'application/json');
    }
    const retryAfter = upstream.headers.get('Retry-After');
    if (retryAfter) outgoing.set('Retry-After', retryAfter);
    const assistantState = upstream.headers.get('X-TenderPilot-Assistant-State');
    if (assistantState === 'disabled' || assistantState === 'provider_not_configured') {
      outgoing.set('X-TenderPilot-Assistant-State', assistantState);
    }
    if (preparation && suffix === 'report' && upstream.ok) {
      outgoing.set('Content-Disposition', 'attachment; filename="tenderpilot-preparation.json"');
    }
    return new Response(upstream.body, { status: upstream.status, headers: outgoing });
  } catch {
    return new Response(null, { status: 502, headers });
  }
}

export const GET = bridge;
export const POST = bridge;
export const PATCH = bridge;
export const DELETE = bridge;
