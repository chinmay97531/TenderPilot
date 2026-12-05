import { z } from 'zod';
import { developmentConnection } from '@/features/tenders/catalog-api';

const ids = z.object({ id: z.uuid(), document: z.uuid(), version: z.uuid() });
const noStore = { 'Cache-Control': 'private, no-store' };

export async function GET(
  request: Request,
  context: RouteContext<'/development/tenders/[id]/documents/[document]/[version]/content'>,
) {
  const parsed = ids.safeParse(await context.params);
  if (!parsed.success) return new Response(null, { status: 404, headers: noStore });
  const { id, document, version } = parsed.data;
  const { address, token, scope } = await developmentConnection();
  const uri = new URL(
    scope + '/tenders/' + id + '/documents/' + document + '/' + version + '/content',
    address + '/',
  );
  if (new URL(request.url).searchParams.get('download') === '1')
    uri.searchParams.set('download', 'true');
  const headers = new Headers({ Authorization: 'Bearer ' + token });
  const range = request.headers.get('Range');
  if (range && /^bytes=\d*-\d*$/.test(range)) headers.set('Range', range);
  let upstream;
  try {
    upstream = await fetch(uri, {
      headers,
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(120_000)]),
    });
  } catch {
    return new Response(null, { status: 502, headers: noStore });
  }
  const responseHeaders = new Headers({
    ...noStore,
    'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
  });
  for (const name of [
    'Content-Type',
    'Content-Length',
    'Content-Range',
    'Content-Disposition',
    'Accept-Ranges',
  ]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}
