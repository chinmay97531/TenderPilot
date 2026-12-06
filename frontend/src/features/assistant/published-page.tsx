'use client';

import { useEffect, useState } from 'react';
import { Download, FileText } from 'lucide-react';
import { z } from 'zod';
import { AccountError, accountRequest } from '@/features/account/client';

const response = z.object({
  items: z.array(z.object({ normalized_text: z.string() })),
  download_available: z.boolean().optional(),
});

export function PublishedPage({ path, page }: { path: string; page: number }) {
  const [text, setText] = useState<string | null>(null);
  const [download, setDownload] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    void accountRequest(path + '?page=' + page)
      .then((data) => {
        if (!active) return;
        const page = response.parse(data);
        setText(page.items[0]?.normalized_text ?? '');
        setDownload(page.download_available ?? false);
      })
      .catch((problem: unknown) => {
        if (active)
          setError(
            problem instanceof AccountError && problem.status === 401
              ? 'Sign in to read this source.'
              : 'This document is unavailable.',
          );
      });
    return () => {
      active = false;
    };
  }, [page, path]);
  async function downloadPDF() {
    setDownloading(true);
    setDownloadError('');
    try {
      const result = await accountRequest<{ url: string }>(path + '/download');
      const url = new URL(result.url);
      if (
        url.protocol !== 'https:' ||
        !url.hostname.endsWith('.amazonaws.com') ||
        url.username ||
        url.password ||
        url.port
      )
        throw new Error();
      window.location.assign(url.href);
    } catch {
      setDownloadError('The PDF download is temporarily unavailable.');
    } finally {
      setDownloading(false);
    }
  }
  if (error) return <p role="alert">{error}</p>;
  if (text === null) return <p role="status">Loading source…</p>;
  return (
    <article className="glass workspace-panel document-reader space-y-3">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <FileText size={18} aria-hidden="true" className="text-primary" /> Page {page}
        </h2>
        {download && (
          <button
            type="button"
            className="control"
            disabled={downloading}
            onClick={() => void downloadPDF()}
          >
            <Download size={16} aria-hidden="true" />{' '}
            {downloading ? 'Preparing download…' : 'Download PDF'}
          </button>
        )}
      </header>
      {downloadError && <p role="alert">{downloadError}</p>}
      <p className="max-w-[76ch] leading-relaxed whitespace-pre-wrap wrap-break-word">
        {text || 'No extract is available for this page.'}
      </p>
    </article>
  );
}
