import { z } from 'zod';

const status = z.enum(['active', 'expired', 'cancelled', 'unknown']);
const httpsUrl = z.url({ protocol: /^https$/ });
const tender = z.object({
  id: z.uuid(),
  reference_number: z.string(),
  title: z.string(),
  organization: z.string().nullable(),
  ministry: z.string().nullable(),
  is_boq: z.boolean().nullable(),
  is_custom: z.boolean().nullable(),
  is_global: z.boolean().nullable(),
  is_high_value: z.boolean().nullable(),

  tender_type: z.enum(['bid', 'reverse_auction']).nullable(),
  quantity: z.string().nullable(),
  parent_reference: z.string().nullable(),
  starts_at: z.iso.datetime({ offset: true }).nullable(),
  starts_on: z.iso.date().nullable(),
  official_url: httpsUrl,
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

export const tenderPage = z.object({
  items: z.array(tender),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  page_size: z.number().int().positive(),
});

const document = z.object({ title: z.string(), url: httpsUrl });
const relation = z.object({ id: z.uuid(), reference_number: z.string() });
export const tenderDetail = tender.extend({
  parent_provider_id: z.string().nullable(),
  parent: relation.nullable(),
  reverse_auctions: z.array(relation),
  external_id: z.string(),
  listing_url: httpsUrl,
  official_url: httpsUrl,
  description: z.string().nullable(),
  last_synced_at: z.iso.datetime({ offset: true }),
  documents: z.array(document.extend({ processing_status: z.literal('linked') })),
  corrigenda: z.array(document.extend({ published_on: z.iso.date().nullable() })),
});

export type Tender = z.output<typeof tender>;

const params = [
  'q',
  'reference',
  'state',
  'city',
  'department',
  'organization',
  'ministry',
  'tender_type',
  'is_boq',
  'is_custom',
  'category',
  'source',
  'status',
  'min_value',
  'max_value',
  'min_emd',
  'max_emd',
  'imported_from',
  'imported_to',
  'published_from',
  'published_to',
  'closing_from',
  'closing_to',
  'msme_exemption',
  'sort',
  'page',
  'page_size',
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

export function tenderKind(
  tender: Pick<Tender, 'source_key' | 'reference_number'> & Partial<Pick<Tender, 'tender_type'>>,
) {
  if (tender.tender_type === 'bid') return 'B';
  if (tender.tender_type === 'reverse_auction') return 'R';
  if (tender.source_key !== 'gem') return null;
  return /^GEM\/\d{4}\/([BR])\/\d+$/.exec(tender.reference_number)?.[1] ?? null;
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

const counts = z.array(z.object({ label: z.string(), count: z.number().int().nonnegative() }));
const timestamp = z.iso.datetime({ offset: true }).nullable();
export const overview = z.object({
  freshness: z
    .array(
      z.object({
        source: z.string(),
        status: z.enum(['succeeded', 'running', 'failed', 'unknown', 'partial']),
        latest_observation: timestamp,
        oldest_observation: timestamp,
        latest_public_sync: timestamp.optional(),
        attempt_overdue: z.boolean().optional(),
        last_attempt: timestamp,
        last_success: timestamp,
        last_document_processed: timestamp,
        stale: z.boolean(),
        documented_notices: z.number().int().nonnegative().optional(),
        repeated_failures: z.boolean().optional(),
        stale_after_hours: z.number().positive().optional(),
        active: z.number().int().nonnegative(),
        total: z.number().int().nonnegative(),
      }),
    )
    .optional(),
  total: z.number().int().nonnegative(),
  bids: z.number().int().nonnegative(),
  reverse_auctions: z.number().int().nonnegative(),
  boq: z.number().int().nonnegative(),
  custom: z.number().int().nonnegative(),
  upcoming_deadlines: z.number().int().nonnegative(),
  sources: counts,
  ministries: counts,
  departments: counts,
  categories: counts,
  recent: z.array(tender),
});

export function formatQuantity(value: string) {
  return new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 }).format(Number(value));
}
