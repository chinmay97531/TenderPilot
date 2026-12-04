import { z } from 'zod';

export const categories = {
  overview: 'Overview',
  eligibility: 'Eligibility',
  financial: 'Financial requirements',
  documents: 'Required documents',
  technical: 'Technical requirements',
  exemptions: 'Exemptions',
  dates: 'Important dates',
  risks: 'Risks and compliance',
} as const;

const categoryKey = z.enum(
  Object.keys(categories) as [keyof typeof categories, ...(keyof typeof categories)[]],
);
const nullableText = z.string().nullable();
const citation = z.object({
  tender_id: z.uuid(),
  document_id: z.uuid(),
  version_id: z.uuid(),
  version_number: z.number(),
  page: z.number(),
  table: z.number().nullable(),
  section: nullableText,
  quote: z.string(),
});
const finding = z.object({
  category: categoryKey,
  key: z.string(),
  statement: z.string(),
  value: nullableText,
  condition: nullableText,
  entity: nullableText,
  unit: nullableText,
  period: nullableText,
  item: nullableText,
  supporting_document: nullableText,
  classification: z.string(),
  exemption: nullableText,
  amount_inr: nullableText,
  percentage: nullableText,
  calendar_date: nullableText,
  status: z.string(),
  listing_value: nullableText,
  severity: nullableText,
  citations: z.array(citation),
});
const result = z.object({
  short_summary: nullableText,
  summary_citations: z.array(citation),
  findings: z.array(finding),
  coverage: z.partialRecord(categoryKey, z.string()),
  roadmap: z.array(
    z.object({
      title: z.string(),
      guidance: z.string(),
      prerequisites: z.array(z.string()),
      required_documents: z.array(z.string()),
      deadline: nullableText,
      tender_specific: z.boolean(),
      citations: z.array(citation),
    }),
  ),
  complexity: z.string(),
  warnings: z.array(z.string()),
  pages_included: z.number(),
  pages_available: z.number(),
  pages_omitted: z.array(z.string()),
  invalid_findings: z.number(),
});
const stage = z.enum([
  'not_requested',
  'blocked',
  'queued',
  'processing',
  'completed',
  'partial',
  'failed',
  'stale',
]);
export const analysisInfo = z.object({
  id: z.uuid(),
  status: stage,
  provider: z.string(),
  model: z.string(),
  created_at: z.string(),
  finished_at: nullableText,
  error_code: nullableText,
  source_versions: z.array(z.uuid()),
  input_tokens: z.number(),
  output_tokens: z.number(),
  cached_tokens: z.number(),
  requests: z.number(),
  estimated_cost: nullableText,
  duration_seconds: z.number().nullable(),
  reuse_count: z.number(),
  result: result.nullable(),
});
export const analysisOverview = z.object({
  status: stage,
  reason: nullableText,
  current: analysisInfo.nullable(),
  history: z.array(analysisInfo),
  has_more: z.boolean(),
});
export const analysisMetrics = z.object({
  total: z.number(),
  queued: z.number(),
  processing: z.number(),
  completed: z.number(),
  partial: z.number(),
  failed: z.number(),
  stale: z.number(),
  reuse_count: z.number(),
  input_tokens: z.number(),
  output_tokens: z.number(),
  cached_tokens: z.number(),
  requests: z.number(),
  citation_failures: z.number(),
  estimated_cost: nullableText,
  average_seconds: z.number().nullable(),
  models: z.record(z.string(), z.number()),
});

export type Citation = z.output<typeof citation>;
export type Result = z.output<typeof result>;
export type Finding = z.output<typeof finding>;

export const stages: Record<z.output<typeof stage>, string> = {
  not_requested: 'Ready for analysis',
  blocked: 'Analysis unavailable',
  queued: 'Queued',
  processing: 'Processing',
  completed: 'Completed',
  partial: 'Partial analysis',
  failed: 'Analysis failed',
  stale: 'Previous analysis is stale',
};

const reasons: Record<string, string> = {
  ai_disabled: 'AI is disabled on the server.',
  no_processed_documents: 'Process a tender document first.',
  provider_configuration_missing: 'Model configuration is missing.',
  external_processing_not_authorized: 'External model processing has not been authorized.',
  private_processing_not_authorized:
    'External processing of protected documents has not been authorized.',
  mock_requires_synthetic_tender:
    'The deterministic provider only accepts synthetic demonstration tenders.',
  pricing_configuration_missing: 'A priced budget requires configured token rates.',
  provider_rate_limited: 'The model provider is rate limiting requests.',
  budget_exhausted: 'The analysis reached its configured budget.',
  provider_timeout: 'The model provider did not respond in time.',
};

export function reasonText(reason: string) {
  return reasons[reason] ?? 'Analysis could not complete. Review the local worker configuration.';
}

export function evidenceHref(citation: Citation) {
  return (
    '/development/tenders/' +
    citation.tender_id +
    '/documents/' +
    citation.document_id +
    '/' +
    citation.version_id +
    '?page=' +
    citation.page
  );
}
