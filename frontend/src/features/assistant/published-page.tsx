'use client';

import { useEffect, useState } from 'react';
import { z } from 'zod';
import { AccountError, accountRequest } from '@/features/account/client';

const response = z.object({ items: z.array(z.object({ normalized_text: z.string() })) });

export function PublishedPage({ path, page }: { path: string; page: number }) {
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    void accountRequest(path + '?page=' + page)
      .then((data) => {
        if (active) setText(response.parse(data).items[0]?.normalized_text ?? '');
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
  if (error) return <p role="alert">{error}</p>;
  if (text === null) return <p role="status">Loading source…</p>;
  return (
    <article className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">Page {page}</h2>
      <p className="whitespace-pre-wrap wrap-break-word">
        {text || 'No extract is available for this page.'}
      </p>
    </article>
  );
}
