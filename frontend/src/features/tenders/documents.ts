import { z } from 'zod';

const date = z.iso.datetime({ offset: true });
const count = z.number().int().nonnegative();
export const version = z.object({
  id: z.uuid(),
  version_number: count,
  original_filename: z.string(),
  status: z.enum(['queued', 'processing', 'completed', 'partial', 'ocr_required', 'failed']),
  size_bytes: count,
  page_count: count.nullable(),
  created_at: date,
  finished_at: date.nullable(),
  available_at: date,
  attempts: count,
  max_attempts: count,
  error_code: z.string().nullable(),
  extractor: z.string().nullable(),
});

const page = { total: count, page: count, page_size: count };
export const documents = z.object({
  ...page,
  items: z.array(
    z.object({
      id: z.uuid(),
      title: z.string(),
      document_type: z.string(),
      reference_state: z.enum(['discovered', 'verified', 'acquired']),
      latest: version.nullable(),
    }),
  ),
});
export const versions = z.object({ ...page, items: z.array(version) });
export const extractedPages = z.object({
  ...page,
  items: z.array(
    z.object({
      page_number: count,
      original_text: z.string(),
      normalized_text: z.string(),
      method: z.enum(['native', 'ocr_required', 'blank', 'failed']),
      warnings: z.array(z.string()),
      tables: z.array(
        z.object({
          method: z.literal('pdfplumber_lines'),
          rows: z.array(z.array(z.string().nullable())),
          warnings: z.array(z.string()),
        }),
      ),
    }),
  ),
});
export const metrics = z.object({
  discovered: count,
  acquired: count,
  queued: count,
  processing: count,
  completed: count,
  partial: count,
  failed: count,
  ocr_required: count,
  extracted_pages: count,
  average_processing_seconds: z.number().nullable(),
  next_retry_at: date.nullable(),
});

export type DocumentVersion = z.output<typeof version>;

export const documentState: Record<DocumentVersion['status'], string> = {
  queued: 'Queued',
  processing: 'Processing',
  completed: 'Extracted',
  partial: 'Partially extracted',
  ocr_required: 'OCR required',
  failed: 'Processing failed',
};

export function canOpen(version: DocumentVersion) {
  return ['completed', 'partial', 'ocr_required'].includes(version.status);
}

export function pageNumber(raw: string | string[] | undefined) {
  return typeof raw === 'string' && /^\d{1,4}$/.test(raw) ? Math.min(5000, Number(raw) || 1) : 1;
}

const acquisitionBatch = z.object({
  documents: z.number(),
  reserved_bytes: z.number(),
  requests: z.number(),
  stored: z.number(),
  duplicates: z.number(),
});

export const acquisitionMetrics = z.object({
  verified_references: z.number().default(0),
  eligible_remaining: z.number().default(0),
  total_http_requests: z.number().default(0),
  daily_http_requests: z.number().default(0),
  daily_request_limit: z.number().default(0),
  document_limit: z.number().default(0),
  batch_byte_limit: z.number().default(0),
  searchable_documents: z.number().default(0),
  next_scheduled: z.string().nullish(),
  last_coordinated: z.string().nullish(),
  batch: acquisitionBatch.nullish(),
  previous_batch: acquisitionBatch.nullish(),
  enabled: z.boolean(),
  tenders: z.number().int().nonnegative(),
  discovered: z.number().int().nonnegative(),
  pending_downloads: z.number().int().nonnegative(),
  download_requests: z.number().int().nonnegative(),
  stored_payloads: z.number().int().nonnegative(),
  downloaded: z.number().int().nonnegative(),
  failed_downloads: z.number().int().nonnegative(),
  stored_pdfs: z.number().int().nonnegative(),
  stored_bytes: z.number().int().nonnegative(),
  extracted: z.number().int().nonnegative(),
  pending_embeddings: z.number().int().nonnegative(),
  indexed: z.number().int().nonnegative(),
  searchable_tenders: z.number().int().nonnegative(),
  last_sync: z.string().nullable(),
  last_worker: z.string().nullable(),
  last_scheduled: z.string().nullable(),
  next_request: z.string().nullable(),
  pause_reason: z.string().nullable(),
  quota_paused: z.boolean().nullable(),
  recent_errors: z.record(z.string(), z.number().int().nonnegative()),
  execution_mode: z.enum(['celery', 'serverless']).default('celery'),
  serverless_document_limit: z.number().int().positive().default(8),
  serverless_time_budget_seconds: z.number().int().positive().default(240),
  lease_active: z.boolean().default(false),
  last_serverless_run: z.record(z.string(), z.unknown()).nullable().optional(),
});
