import { z } from 'zod';

const timestamp = z.iso.datetime({ offset: true });
export const ingestionMonitor = z.object({
  sources: z.array(
    z.object({
      key: z.string(),
      name: z.string(),
      enabled: z.boolean(),
      last_attempt: timestamp.nullable(),
      last_success: timestamp.nullable(),
    }),
  ),
  runs: z.array(
    z.object({
      id: z.uuid(),
      source_key: z.string(),
      status: z.enum(['running', 'succeeded', 'failed']),
      created_at: timestamp,
      finished_at: timestamp.nullable(),
      duration_seconds: z.number().nullable(),
      pages_processed: z.number(),
      records_seen: z.number(),
      records_inserted: z.number(),
      records_updated: z.number(),
      records_skipped: z.number(),
      records_failed: z.number(),
      unchanged: z.number().nullable(),
      duplicates: z.number().nullable(),
      last_successful_page: z.number().nullable(),
      next_page: z.number().nullable(),
      retry_not_before: timestamp.nullable(),
      issue: z.enum(['rate_limited', 'invalid_records', 'run_error']).nullable(),
    }),
  ),
  page: z.number().int().positive(),
  page_size: z.number().int().positive(),
  total: z.number().int().nonnegative(),
});
