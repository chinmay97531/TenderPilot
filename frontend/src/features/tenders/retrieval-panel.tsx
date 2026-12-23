'use client';

import { Search, ArrowRight } from 'lucide-react';
import Link from 'next/link';
import { useActionState } from 'react';
import { rebuildIndex, searchDocuments } from './retrieval-actions';
import type { Index } from './retrieval-schema';

export function SearchPanel({
  tender,
  ready,
  pending,
}: {
  tender: string;
  ready: number;
  pending: number;
}) {
  const [result, action, searching] = useActionState(searchDocuments.bind(null, tender), {});
  return (
    <section className="glass space-y-4 p-5">
      <h2 className="text-xl font-semibold">Search tender documents</h2>
      <p className="text-sm text-muted-foreground" role="status">
        {ready} indexed {ready === 1 ? 'version' : 'versions'}
        {pending ? ' · ' + pending + ' queued or processing' : ''}
      </p>
      <form className="flex flex-wrap items-end gap-3" action={action}>
        <label className="space-y-1">
          <span>Search passages</span>
          <input className="control block" name="query" required minLength={2} maxLength={360} />
        </label>
        <label className="space-y-1">
          <span>Search mode</span>
          <select className="control block" name="mode" defaultValue="hybrid">
            <option value="hybrid">Hybrid</option>
            <option value="keyword">Keyword</option>
            <option value="semantic">Semantic</option>
          </select>
        </label>
        <button className="control" disabled={searching}>
          <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
          {searching ? 'Searching…' : 'Search documents'}
        </button>
      </form>
      {result.error && <p role="alert">{result.error}</p>}
      {result.passages?.length === 0 && <p role="status">No matching indexed passages.</p>}
      {result.passages?.map((passage) => (
        <article className="surface space-y-2 p-4" key={passage.chunk_id}>
          <h3 className="font-semibold">{passage.document_name}</h3>
          <Link
            className="text-primary underline"
            href={
              '/development/tenders/' +
              tender +
              '/documents/' +
              passage.document_id +
              '/' +
              passage.version_id +
              '?page=' +
              passage.page_start
            }
          >
            Version {passage.version_number} · Page {passage.page_start}
            {passage.page_end > passage.page_start && '–' + passage.page_end}
          </Link>
          {passage.section && <p className="font-medium">{passage.section}</p>}
          <p className="whitespace-pre-wrap break-words">{passage.content}</p>
        </article>
      ))}
    </section>
  );
}

export function IndexPanel({
  tender,
  document,
  version,
  index,
  readOnly = false,
}: {
  tender: string;
  document: string;
  version: string;
  index: Index;
  readOnly?: boolean;
}) {
  const [notice, action, pending] = useActionState(
    rebuildIndex.bind(null, tender, document, version),
    '',
  );
  const job = index.job;
  const busy = job && ['queued', 'chunking', 'embedding'].includes(job.status);
  return (
    <section className="glass space-y-2 p-4">
      <h2 className="font-semibold">Document indexing</h2>
      <p>Extraction {index.extraction.replaceAll('_', ' ')}</p>
      <p>
        Chunking{' '}
        {job?.chunks_built ? 'complete' : job?.status === 'chunking' ? 'in progress' : 'pending'}
      </p>
      <p>
        Embeddings {job ? job.embedded_count + ' / ' + job.chunk_count : 'pending'}
        {job?.status === 'ready' && ' · Search ready'}
      </p>
      {job?.error_code && <p role="alert">{job.error_code.replaceAll('_', ' ')}</p>}
      {!index.provider_available && <p role="status">The embedding provider is unavailable.</p>}
      {!readOnly &&
        index.provider_available &&
        !busy &&
        (job?.status !== 'ready' || index.can_rebuild_ready) &&
        ['completed', 'partial'].includes(index.extraction) && (
          <form action={action}>
            <button className="control" disabled={pending}>
              <ArrowRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              {pending ? 'Queuing…' : job ? 'Rebuild index' : 'Build index'}
            </button>
          </form>
        )}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
