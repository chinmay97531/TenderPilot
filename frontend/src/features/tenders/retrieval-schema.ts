import { z } from 'zod';

export const indexStatus = z.object({
  extraction: z.string(),
  provider_available: z.boolean().default(true),
  can_rebuild_ready: z.boolean().default(true),
  job: z
    .object({
      status: z.enum(['queued', 'chunking', 'embedding', 'ready', 'failed']),
      chunks_built: z.boolean(),
      chunk_count: z.number().int().nonnegative(),
      embedded_count: z.number().int().nonnegative(),
      error_code: z.string().nullable(),
    })
    .nullable(),
});

export const indexStats = z.object({
  jobs: z.record(z.string(), z.number().int().nonnegative()),
  chunks: z.number().int().nonnegative(),
  embeddings: z.number().int().nonnegative(),
});

export const passages = z.array(
  z.object({
    chunk_id: z.uuid(),
    document_id: z.uuid(),
    version_id: z.uuid(),
    version_number: z.number().int().positive(),
    document_name: z.string(),
    section: z.string(),
    page_start: z.number().int().positive(),
    page_end: z.number().int().positive(),
    content: z.string(),
  }),
);

export type Index = z.output<typeof indexStatus>;
export type Passage = z.output<typeof passages>[number];

export type SearchState = { passages?: Passage[]; error?: string };
