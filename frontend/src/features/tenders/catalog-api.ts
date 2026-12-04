import 'server-only';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import { checkDevelopmentAccess, localCatalogToken } from '@/lib/development-auth';
import { cache } from 'react';
import { createApiClient } from '@/lib/api-client';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';
import { overview, tenderDetail, tenderPage } from './catalog';

function catalogClient() {
  const configured = process.env.API_INTERNAL_BASE_URL;
  return createApiClient(configured ? parseApiBaseUrl(configured) : publicEnv.apiBaseUrl);
}

// Coalesce identical reads within a render. Each HTTP response remains uncached.
const getCatalogPage = cache(async (query: string) =>
  catalogClient()(query ? 'tenders?' + query : 'tenders', tenderPage),
);

export function listTenders(search: URLSearchParams) {
  return getCatalogPage(search.toString());
}

export function latestObserved() {
  return listTenders(new URLSearchParams({ sort: 'observed', page_size: '3' }));
}

export function readTender(id: string) {
  return catalogClient()('tenders/' + encodeURIComponent(id), tenderDetail);
}

export const developmentConnection = cache(async () => {
  const token = localCatalogToken();
  if (checkDevelopmentAccess(await headers(), token) !== 200 || !token) notFound();
  const address = parseApiBaseUrl(process.env.API_INTERNAL_BASE_URL ?? publicEnv.apiBaseUrl);
  if (!['127.0.0.1', '[::1]'].includes(new URL(address).hostname)) {
    throw new Error('The development catalog requires an explicit loopback API address.');
  }
  return { address, token };
});

export const developmentClient = cache(async () => {
  const { address, token } = await developmentConnection();
  return createApiClient(address, token);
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
  return get(development ? 'development/overview' : 'tenders/overview', overview);
}
