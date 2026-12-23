import { Search } from 'lucide-react';
import { PageHeading } from '@/components/ui/workspace';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { developmentClient } from '@/features/tenders/catalog-api';
import { extractedPages, pageNumber } from '@/features/tenders/documents';
import { ApiError, apiFailure } from '@/lib/api-client';
import { IndexPanel } from '@/features/tenders/retrieval-panel';
import { indexStatus } from '@/features/tenders/retrieval-schema';
import { demoDisabled } from '@/lib/development-auth';

export default async function ExtractedVersion({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/documents/[document]/[version]'>) {
  const keys = z
    .object({ id: z.uuid(), document: z.uuid(), version: z.uuid() })
    .safeParse(await params);
  if (!keys.success) notFound();
  const { id, document, version } = keys.data;
  const base = 'development/tenders/' + id + '/documents/' + document;
  const raw = await searchParams;
  const page = pageNumber(raw.page);
  const q = typeof raw.q === 'string' ? raw.q.trim().slice(0, 120) : '';
  const api = await developmentClient();
  const view = '/' + base + '/' + version;
  const query = new URLSearchParams({ page: String(page), ...(q ? { q } : {}) });
  const indexing = api(base + '/' + version + '/index', indexStatus).catch(() => null);
  let results;
  let error;
  try {
    results = await api(base + '/' + version + '/pages?' + query, extractedPages);
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 404) notFound();
    error = apiFailure(cause, 'Extracted pages are temporarily unavailable.');
  }
  const result = results?.items[0];
  const index = await indexing;
  const href = (index: number) =>
    view + '?' + new URLSearchParams({ page: String(index), ...(q ? { q } : {}) });
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link href={'/' + base} className="text-primary">
        Document versions
      </Link>
      <PageHeading className="glass workspace-welcome" title="Extracted document" />
      {index && (
        <IndexPanel
          tender={id}
          document={document}
          version={version}
          index={index}
          readOnly={!demoDisabled()}
        />
      )}
      <form className="glass flex flex-wrap items-end gap-3 p-4" action={view}>
        <label className="space-y-1">
          <span>Search extracted text</span>
          <input className="control block" name="q" defaultValue={q} maxLength={120} />
        </label>
        <button type="submit" className="control">
          <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
          Search
        </button>
        {q && (
          <Link href={view} className="text-primary">
            Clear search
          </Link>
        )}
      </form>
      {error && (
        <p role="alert" className="surface p-5">
          {error}
        </p>
      )}
      {result ? (
        <section className="surface space-y-4 p-5">
          <div className="flex flex-wrap justify-between gap-3">
            <h2 className="text-xl font-semibold">Page {result.page_number}</h2>
            {result.method !== 'failed' && (
              <a
                href={view + '/content#page=' + result.page_number}
                target="_blank"
                rel="noreferrer"
                className="text-primary"
              >
                View original PDF page
              </a>
            )}
          </div>
          {result.method === 'ocr_required' && <p>OCR required for this page.</p>}
          {result.warnings.map((warning) => (
            <p key={warning} className="text-muted-foreground">
              {warning.replaceAll('_', ' ')}
            </p>
          ))}
          <p className="whitespace-pre-wrap break-words">
            {result.normalized_text || 'No extracted text for this page.'}
          </p>
          {result.tables.map((table, tableIndex) => (
            <div
              className="glass-table"
              tabIndex={0}
              role="region"
              aria-label="Extracted table"
              key={tableIndex}
            >
              <table className="w-full text-sm">
                <caption className="text-left text-muted-foreground">
                  Table {tableIndex + 1} · Automated extraction. Check the original PDF.
                </caption>
                <tbody>
                  {table.rows.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      {row.map((cell, cellIndex) => (
                        <td className="border border-border p-2" key={cellIndex}>
                          {cell ?? '—'}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </section>
      ) : (
        !error && (
          <p className="surface p-5">
            {q
              ? 'No extracted pages matched your search.'
              : 'No extracted pages available for this version.'}
          </p>
        )
      )}
      {results && (page > 1 || page < results.total) && (
        <nav aria-label="Extracted pages" className="flex gap-4 text-primary">
          {page > 1 && <Link href={href(page - 1)}>Previous page</Link>}
          {page < results.total && <Link href={href(page + 1)}>Next page</Link>}
        </nav>
      )}
    </main>
  );
}
