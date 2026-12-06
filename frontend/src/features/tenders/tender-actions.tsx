'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { accountRequest, AccountError } from '@/features/account/client';

export function TenderActions({
  tender,
  recordView = true,
}: {
  tender: string;
  recordView?: boolean;
}) {
  const path = 'saved-tenders/' + tender;
  const [saved, setSaved] = useState<boolean>();
  const [error, setError] = useState('');
  const [signIn, setSignIn] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    if (!recordView) return;
    void accountRequest<{ saved: boolean }>(path)
      .then((result) => {
        if (active) setSaved(result.saved);
        void accountRequest('viewed-tenders/' + tender, 'PUT').catch(() => undefined);
      })
      .catch((problem: unknown) => {
        if (!active) return;
        if (problem instanceof AccountError && problem.status === 401) setSignIn(true);
        else setError('Saved tender status is unavailable.');
      });
    return () => {
      active = false;
    };
  }, [path, recordView, tender]);

  async function toggle() {
    setBusy(true);
    setError('');
    try {
      await accountRequest(path, saved ? 'DELETE' : 'PUT');
      setSaved(!saved);
    } catch (problem) {
      if (problem instanceof AccountError && problem.status === 401) setSignIn(true);
      else setError('The saved tender could not be updated.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {signIn ? (
        <Link
          className="control"
          href={'/sign-in?next=' + encodeURIComponent('/tenders/' + tender)}
        >
          Sign in to save
        </Link>
      ) : (
        <button
          type="button"
          className="control"
          disabled={busy || (recordView && saved === undefined)}
          aria-pressed={saved}
          onClick={() => void toggle()}
        >
          {saved ? 'Remove saved tender' : 'Save tender'}
        </button>
      )}

      {error && <p role="alert">{error}</p>}
    </div>
  );
}
