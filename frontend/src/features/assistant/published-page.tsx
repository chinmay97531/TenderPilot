'use client';

import {
  Search,
  ArrowLeft,
  RefreshCw,
  FileText,
  Download,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
import { useEffect, useState } from 'react';
import { z } from 'zod';
import { AccountError, accountRequest } from '@/features/account/client';

const response = z.object({
  items: z.array(
    z.object({
      normalized_text: z.string(),
      page_number: z.number().int().positive(),
      method: z.string(),
    }),
  ),
  total: z.number().int().nonnegative(),
  download_available: z.boolean().optional(),
});

type Selection = { page: number; query: string };

function Highlight({ text, term }: { text: string; term: string }) {
  if (!term) return text;
  // Literal matching only, even for expressions copied from an untrusted document.
  if (term.length > 120) {
    const start = text.indexOf(term);
    if (start < 0) return text;
    return (
      <>
        {text.slice(0, start)}
        <mark className="bg-amber-200 text-slate-950">{term}</mark>
        {text.slice(start + term.length)}
      </>
    );
  }
  const literal = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return text.split(new RegExp('(' + literal + ')', 'iu')).map((part, i) =>
    i % 2 ? (
      <mark key={i} className="bg-amber-200 text-slate-950">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

export function PublishedPage({
  path,
  page,
  passage = '',
}: {
  path: string;
  page: number;
  passage?: string;
}) {
  const [{ page: index, query }, setSelection] = useState<Selection>({ page, query: '' });
  const [entry, setEntry] = useState('');
  const [retry, setRetry] = useState(0);
  const request = path + '?page=' + index + (query ? '&q=' + encodeURIComponent(query) : '');
  const [loaded, setLoaded] = useState<{
    request: string;
    result?: z.output<typeof response>;
    error?: string;
  }>();
  const [pdf, setPDF] = useState('');
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  useEffect(() => {
    let active = true;
    void accountRequest(request)
      .then((data) => {
        if (active) setLoaded({ request, result: response.parse(data) });
      })
      .catch((problem: unknown) => {
        if (active)
          setLoaded({
            request,
            error:
              problem instanceof AccountError && problem.status === 401
                ? 'Sign in to read this source.'
                : 'This document is unavailable.',
          });
      });
    return () => {
      active = false;
    };
  }, [request, retry]);
  async function downloadPDF(inline: boolean) {
    setDownloading(true);
    setDownloadError('');
    try {
      const result = await accountRequest<{ url: string }>(
        path + '/download' + (inline ? '?inline=true' : ''),
      );
      const url = new URL(result.url);
      if (
        url.protocol !== 'https:' ||
        !/(^|\.)s3([.-][a-z0-9-]+)?\.amazonaws\.com$/.test(url.hostname) ||
        url.username ||
        url.password ||
        url.port
      )
        throw new Error();
      if (inline) {
        if (!url.searchParams.get('response-content-disposition')?.startsWith('inline;'))
          throw new Error();
        setPDF(url.href);
      } else window.location.assign(url.href);
    } catch {
      setDownloadError('The original PDF is temporarily unavailable. Use the extracted text.');
    } finally {
      setDownloading(false);
    }
  }
  const result = loaded?.request === request ? loaded.result : undefined;
  const error = loaded?.request === request ? loaded.error : undefined;
  const item = result?.items[0];
  const text = item?.normalized_text ?? '';
  const term = query || (item?.page_number === page ? passage.trim() : '');
  const matched =
    term &&
    (term.length > 120 ? text.includes(term) : text.toLowerCase().includes(term.toLowerCase()));
  const reset = () => {
    setSelection({ page, query: '' });
    setEntry('');
  };
  return (
    <article className="glass workspace-panel document-reader space-y-3">
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setSelection({ page: 1, query: entry.trim() });
        }}
      >
        <input
          type="search"
          aria-label="Find in this document"
          placeholder="Find in this document"
          className="control min-w-0 flex-1"
          maxLength={120}
          required
          value={entry}
          onChange={(e) => setEntry(e.target.value)}
        />
        <button disabled={!entry.trim()} className="control">
          <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
          Find
        </button>
      </form>
      {(query || index !== page) && (
        <button type="button" className="text-sm text-primary underline min-h-10" onClick={reset}>
          <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
          Return to page {page}
        </button>
      )}
      {error && (
        <div role="alert">
          {error}{' '}
          <button
            className="control"
            onClick={() => {
              setLoaded(undefined);
              setRetry((n) => n + 1);
            }}
          >
            <RefreshCw size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Retry
          </button>
        </div>
      )}
      {!result && !error && <LoadingState layout="document" label="Loading source…" />}
      {result && (
        <>
          <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
            <h2 aria-live="polite" className="flex items-center gap-2 text-base font-semibold">
              <FileText size={18} aria-hidden="true" className="text-primary" />
              {item
                ? 'Page ' +
                  item.page_number +
                  (query ? ' · Match ' + index + ' of ' + result.total : ' of ' + result.total)
                : query
                  ? 'No matching pages'
                  : 'Page unavailable'}
            </h2>
            <div className="flex gap-1">
              <button
                type="button"
                className="control"
                aria-label={query ? 'Previous match' : 'Previous page'}
                disabled={index <= 1}
                onClick={() => setSelection({ query, page: index - 1 })}
              >
                <ChevronLeft size={16} />
              </button>
              <button
                type="button"
                className="control"
                aria-label={query ? 'Next match' : 'Next page'}
                disabled={index >= Math.min(1000, result.total)}
                onClick={() => setSelection({ query, page: index + 1 })}
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </header>
          {result.download_available && item && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="control"
                disabled={downloading}
                onClick={() => (pdf ? setPDF('') : void downloadPDF(true))}
              >
                <FileText size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                {pdf ? 'Extracted text' : 'View PDF'}
              </button>
              <button
                type="button"
                className="control"
                disabled={downloading}
                onClick={() => void downloadPDF(false)}
              >
                <Download size={16} aria-hidden="true" /> Download PDF
              </button>
            </div>
          )}
          {downloadError && <p role="alert">{downloadError}</p>}
          {item && (
            <>
              <details className="text-sm text-muted-foreground">
                <summary className="cursor-pointer py-2">Processing details</summary>
                <ol className="list-decimal pl-5">
                  <li>Published page loaded</li>
                  <li>Extraction · {item.method.replaceAll('_', ' ')}</li>
                  {term && (
                    <li>
                      {matched
                        ? 'Text located on this page'
                        : 'Exact text unavailable. Verify the page manually.'}
                    </li>
                  )}
                </ol>
              </details>
              {term && !matched && (
                <p className="text-sm">
                  Exact highlight unavailable. Check the original page and adjacent clauses.
                </p>
              )}
              {pdf && result.download_available ? (
                <>
                  <iframe
                    title="Original tender PDF"
                    key={item.page_number}
                    src={pdf + '#page=' + item.page_number}
                    referrerPolicy="no-referrer"
                    className="h-[55dvh] w-full border border-border"
                  />
                  <p className="text-sm">
                    If the viewer cannot open this page, use extracted text or download the
                    original.
                  </p>
                </>
              ) : (
                <p className="max-w-[76ch] leading-relaxed whitespace-pre-wrap wrap-anywhere">
                  {text ? (
                    <Highlight text={text} term={matched ? term : ''} />
                  ) : (
                    'No extract is available for this page.'
                  )}
                </p>
              )}
            </>
          )}
        </>
      )}
    </article>
  );
}
