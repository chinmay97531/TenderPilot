import { z } from 'zod';
import { developmentConnection } from '@/features/tenders/catalog-api';

const cacheHeaders = { 'Cache-Control': 'private, no-store', 'Content-Type': 'application/json' };
type AnalysisRoute = '/development/tenders/[id]/analysis/data';

async function proxy(request: Request, params: { id: string }) {
  if (!z.uuid().safeParse(params.id).success)
    return new Response(null, { status: 404, headers: cacheHeaders });
  if (request.method === 'POST') {
    const host = request.headers.get('host');
    const origin = request.headers.get('origin');
    if (origin !== 'http://' + host || request.headers.get('sec-fetch-site') === 'cross-site') {
      return new Response(null, { status: 403, headers: cacheHeaders });
    }
  }
  const { address, token } = await developmentConnection();
  const target = new URL('development/tenders/' + params.id + '/analysis', address + '/');
  const query = new URL(request.url).searchParams;
  const version = query.get('version');
  if (request.method === 'GET' && version && z.uuid().safeParse(version).success)
    target.pathname += '/' + version;
  if (request.method === 'GET') {
    const offset = query.get('offset');
    if (offset && /^\d{1,4}$/.test(offset)) target.searchParams.set('offset', offset);
  }
  if (request.method === 'POST' && query.get('retry') === '1')
    target.searchParams.set('retry', 'true');
  try {
    const response = await fetch(target, {
      method: request.method,
      headers: { Authorization: 'Bearer ' + token },
      redirect: 'error',
      cache: 'no-store',
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(10_000)]),
    });
    return new Response(response.body, { status: response.status, headers: cacheHeaders });
  } catch {
    return new Response(null, { status: 502, headers: cacheHeaders });
  }
}

export async function GET(request: Request, context: RouteContext<AnalysisRoute>) {
  return proxy(request, await context.params);
}

export async function POST(request: Request, context: RouteContext<AnalysisRoute>) {
  return proxy(request, await context.params);
}
