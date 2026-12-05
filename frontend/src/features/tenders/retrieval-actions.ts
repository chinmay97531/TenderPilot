'use server';

import { revalidatePath } from 'next/cache';
import { z } from 'zod';
import { developmentConnection } from './catalog-api';
import { indexStatus, passages, type SearchState } from './retrieval-schema';

async function request(path: string, body?: object) {
  const { address, token, scope } = await developmentConnection();
  return fetch(address + '/' + scope + '/tenders/' + path, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(35_000),
    redirect: 'error',
    cache: 'no-store',
  });
}

export async function searchDocuments(
  tender: string,
  _previous: SearchState,
  input: FormData,
): Promise<SearchState> {
  const valid = z
    .object({
      tender: z.uuid(),
      query: z.string().trim().min(2).max(360),
      mode: z.enum(['keyword', 'semantic', 'hybrid']),
    })
    .safeParse({ tender, query: input.get('query'), mode: input.get('mode') });
  if (!valid.success) return { error: 'Enter a search of 2 to 360 characters.' };
  try {
    const response = await request(valid.data.tender + '/documents/search', {
      query: valid.data.query,
      mode: valid.data.mode,
    });
    if (response.status === 503 && valid.data.mode !== 'keyword')
      return { error: 'Semantic search is currently unavailable. Try keyword search.' };
    if (!response.ok) return { error: 'Document search is unavailable.' };
    return { passages: passages.parse(await response.json()) };
  } catch {
    return { error: 'Document search is unavailable.' };
  }
}

export async function rebuildIndex(
  tender: string,
  document: string,
  version: string,
): Promise<string> {
  const keys = z.tuple([z.uuid(), z.uuid(), z.uuid()]).safeParse([tender, document, version]);
  if (!keys.success) return 'The document version is unavailable.';
  try {
    const base = tender + '/documents/' + document + '/' + version;
    const response = await request(base + '/index');
    if (!response.ok) return 'Indexing could not be queued.';
    indexStatus.parse(await response.json());
    revalidatePath('/development/tenders/' + base);
    revalidatePath('/development/tenders/' + tender + '/documents');
    return 'Indexing queued. Refresh the page to check progress.';
  } catch {
    return 'Indexing could not be queued.';
  }
}
