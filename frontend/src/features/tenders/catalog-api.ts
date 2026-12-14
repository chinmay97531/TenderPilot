import 'server-only';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import {
  demoAccess,
  demoDisabled,
  localCatalogToken,
  protectedCatalogAccess,
} from '@/lib/development-auth';
import { cache } from 'react';
import type { ZodType } from 'zod';
import { createApiClient } from '@/lib/api-client';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';
import { overview, tenderDetail, tenderPage } from './catalog';

// Aggregates and detail reads can exceed the default timeout on a busy catalog.
const catalogTimeout = 15_000;

function catalogClient() {
  const configured = process.env.API_INTERNAL_BASE_URL;
  return createApiClient(configured ? parseApiBaseUrl(configured) : publicEnv.apiBaseUrl);
}

// Coalesce identical reads within a render. Each HTTP response remains uncached.
const getCatalogPage = cache(async (query: string) =>
  catalogClient()(query ? 'tenders?' + query : 'tenders', tenderPage, undefined, catalogTimeout),
);

export function listTenders(search: URLSearchParams) {
  return getCatalogPage(search.toString());
}

export function latestObserved() {
  return listTenders(new URLSearchParams({ sort: 'observed', page_size: '3' }));
}

export function readTender(id: string) {
  return catalogClient()(
    'tenders/' + encodeURIComponent(id),
    tenderDetail,
    undefined,
    catalogTimeout,
  );
}

export const developmentConnection = cache(async () => {
  const incoming = await headers();
  const address = parseApiBaseUrl(process.env.API_INTERNAL_BASE_URL ?? publicEnv.apiBaseUrl);
  if (!demoDisabled()) {
    const demo = demoAccess(incoming);
    if (!demo) notFound();
    if (address !== 'http://demo-backend:8000/api/v1') throw new Error('Invalid demo API address.');
    return { address, token: demo.apiToken, scope: 'demo' } as const;
  }
  const token = localCatalogToken();
  if (protectedCatalogAccess(incoming) !== 200 || !token) notFound();
  if (!['127.0.0.1', '[::1]'].includes(new URL(address).hostname)) {
    throw new Error('The development catalog requires an explicit loopback API address.');
  }
  return { address, token, scope: 'development' } as const;
});

export const developmentClient = cache(async () => {
  const { address, token, scope } = await developmentConnection();
  const get = createApiClient(address, token);
  return <T>(path: string, ...args: [ZodType<T>, AbortSignal?, number?]) =>
    get(path.replace(/^development\//, scope + '/'), ...args);
});

export async function listDevelopmentTenders(search: URLSearchParams) {
  const get = await developmentClient();
  return get('development/tenders?' + search.toString(), tenderPage);
}

export async function readDevelopmentTender(id: string) {
  const get = await developmentClient();
  return get('development/tenders/' + encodeURIComponent(id), tenderDetail);
}

export async function readOverview(development = false) {
  const get = development ? await developmentClient() : catalogClient();
  return get(
    development ? 'development/overview' : 'tenders/overview',
    overview,
    undefined,
    development ? undefined : catalogTimeout,
  );
}
