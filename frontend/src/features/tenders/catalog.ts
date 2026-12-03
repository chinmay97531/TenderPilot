import { z } from 'zod';
import { createApiClient } from '@/lib/api-client';
import { parseApiBaseUrl, publicEnv } from '@/lib/env';

const status = z.enum(['active', 'expired', 'cancelled', 'unknown']);
const httpsUrl = z.url({ protocol: /^https$/ });
const tender = z.object({
  id: z.uuid(),
  reference_number: z.string(),
  title: z.string(),
  organization: z.string().nullable(),
  department: z.string().nullable(),
  state: z.string().nullable(),
  city: z.string().nullable(),
  category: z.string().nullable(),
  estimated_value: z.string().nullable(),
  emd: z.string().nullable(),
  published_on: z.iso.date().nullable(),
  closes_at: z.iso.datetime({ offset: true }).nullable(),
  status,
  msme_exemption: z.boolean().nullable(),
  source_key: z.string(),
  source_name: z.string(),
});

const tenderPage = z.object({
  items: z.array(tender),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  page_size: z.number().int().positive(),
});

const document = z.object({ title: z.string(), url: httpsUrl });
const detail = tender.extend({
  external_id: z.string(),
  listing_url: httpsUrl,
  official_url: httpsUrl,
  description: z.string().nullable(),
  last_synced_at: z.iso.datetime({ offset: true }),
  documents: z.array(document),
  corrigenda: z.array(document.extend({ published_on: z.iso.date().nullable() })),
});

export type Tender = z.output<typeof tender>;

const params = [
  'q',
  'reference',
  'state',
  'city',
  'department',
  'category',
  'source',
  'status',
  'min_value',
  'max_value',
  'min_emd',
  'max_emd',
  'published_from',
  'published_to',
  'closing_from',
  'closing_to',
  'msme_exemption',
  'sort',
  'page',
] as const;

export function catalogParams(raw: Record<string, string | string[] | undefined>) {
  const result = new URLSearchParams();
  for (const key of params) {
    const value = raw[key];
    const first = Array.isArray(value) ? value[0] : value;
    if (first?.trim()) result.set(key, first.trim());
  }
  return result;
}

function catalogClient() {
  const configured = process.env.API_INTERNAL_BASE_URL;
  return createApiClient(configured ? parseApiBaseUrl(configured) : publicEnv.apiBaseUrl);
}

export function listTenders(search: URLSearchParams) {
  return catalogClient()('tenders?' + search.toString(), tenderPage);
}

export function readTender(id: string) {
  return catalogClient()('tenders/' + encodeURIComponent(id), detail);
}

export const statusLabels: Record<Tender['status'], string> = {
  active: 'Open by deadline',
  expired: 'Closed',
  cancelled: 'Cancelled',
  unknown: 'Status unavailable',
};

export function publishedDate(value: string | null) {
  return value
    ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone: 'UTC' }).format(
        new Date(value),
      )
    : 'Unavailable';
}

export function closingDate(value: string | null) {
  return value
    ? new Intl.DateTimeFormat('en-IN', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'Asia/Kolkata',
      }).format(new Date(value)) + ' IST'
    : 'Unavailable';
}

export function money(value: string | null) {
  return value === null
    ? 'Unavailable'
    : new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: 'INR',
        minimumFractionDigits: 0,
      }).format(Number(value));
}
