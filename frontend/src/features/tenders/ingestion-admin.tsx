'use client';

import { useEffect, useState } from 'react';
import { buttonClass } from '@/components/ui/button';
import { PageHeading } from '@/components/ui/workspace';
import { accountRequest, AccountError, refreshSession } from '@/features/account/client';
import type { UserAccount } from '@/features/account/types';
import { closingDate } from '@/features/tenders/catalog';

type IngestionStatus = {
  execution_mode: string;
  document_limit: number;
  time_budget_seconds: number;
  fetch_data: boolean;
  gem_live_authorized: boolean;
  gem_budget_ready: boolean;
  lease_active: boolean;
  lease_owner: string | null;
  lease_until: string | null;
  last_run: Record<string, unknown> | null;
  last_coordinated: string | null;
  remaining_documents: number;
  pending_downloads: number;
  failed_downloads: number;
  pending_embeddings: number;
  quota_paused: boolean | null;
  daily_http_requests: number;
  daily_request_limit: number;
  pause_reason: string | null;
  acquisition_enabled: boolean;
};

async function ingestionFetch(path: 'status' | 'run', method: 'GET' | 'POST') {
  const init: RequestInit = { method, cache: 'no-store' };
  let response = await fetch('/api/admin/ingestion/' + path, init);
  if (response.status === 401 && (await refreshSession())) {
    response = await fetch('/api/admin/ingestion/' + path, init);
  }
  return response;
}

async function loadStatus() {
  const response = await ingestionFetch('status', 'GET');
  if (!response.ok) throw new AccountError(response.status);
  return (await response.json()) as IngestionStatus;
}

export function IngestionAdmin() {
  const [user, setUser] = useState<UserAccount | null>(null);
  const [status, setStatus] = useState<IngestionStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    void accountRequest<UserAccount>('auth/me')
      .then((account) => {
        setUser(account);
        if (account.role !== 'admin') {
          setError('Administrator access is required.');
          return;
        }
        return loadStatus().then(setStatus);
      })
      .catch((failure: unknown) => {
        setError(
          failure instanceof AccountError
            ? failure.message
            : 'Unable to load ingestion status.',
        );
      });
  }, []);

  async function runBatch() {
    setRunning(true);
    setMessage(null);
    setError(null);
    try {
      const response = await ingestionFetch('run', 'POST');
      if (response.status === 409) {
        setMessage('Another ingestion cycle still holds the lease.');
      } else if (!response.ok) {
        throw new AccountError(response.status);
      } else {
        setMessage('Bounded ingestion cycle completed.');
      }
      setStatus(await loadStatus());
    } catch (failure) {
      setError(
        failure instanceof AccountError ? failure.message : 'Bounded ingestion cycle failed.',
      );
    } finally {
      setRunning(false);
    }
  }

  if (error && !user) {
    return (
      <main className="shell space-y-6 py-8">
        <PageHeading title="Ingestion operations" description="Administrator controls." />
        <p role="alert">{error}</p>
      </main>
    );
  }

  if (user && user.role !== 'admin') {
    return (
      <main className="shell space-y-6 py-8">
        <PageHeading title="Ingestion operations" description="Administrator controls." />
        <p role="alert">Administrator access is required.</p>
      </main>
    );
  }

  const lastRun = status?.last_run;
  const rows = status
    ? [
        ['Execution mode', status.execution_mode],
        ['Document limit', status.document_limit],
        ['Time budget (s)', status.time_budget_seconds],
        ['FETCH_DATA', status.fetch_data ? 'true' : 'false'],
        ['GEM_LIVE_AUTHORIZED', status.gem_live_authorized ? 'true' : 'false'],
        ['Budget ready', status.gem_budget_ready ? 'Yes' : 'No'],
        ['Acquisition enabled', status.acquisition_enabled ? 'Yes' : 'No'],
        ['Lease active', status.lease_active ? 'Yes' : 'No'],
        ['Remaining eligible documents', status.remaining_documents],
        ['Pending downloads', status.pending_downloads],
        ['Failed downloads', status.failed_downloads],
        ['Pending embeddings', status.pending_embeddings],
        [
          'Requests today (UTC)',
          `${status.daily_http_requests} / ${status.daily_request_limit}`,
        ],
        [
          'Gemini quota',
          status.quota_paused === null
            ? 'Unavailable'
            : status.quota_paused
              ? 'Paused'
              : 'Available',
        ],
        [
          'Last coordinated',
          status.last_coordinated ? closingDate(status.last_coordinated) : 'None',
        ],
        [
          'Last run finished',
          lastRun && typeof lastRun.finished_at === 'string'
            ? closingDate(lastRun.finished_at)
            : 'None',
        ],
        [
          'Last run status',
          lastRun && typeof lastRun.stop_reason === 'string' ? String(lastRun.stop_reason) : 'None',
        ],
        ['Pause reason', status.pause_reason?.replaceAll('_', ' ') ?? 'None'],
      ]
    : [];

  return (
    <main className="shell space-y-6 py-8">
      <PageHeading
        title="Ingestion operations"
        description="Run a bounded serverless ingestion cycle without a permanent Celery worker."
      />
      {error && <p role="alert">{error}</p>}
      {message && <p>{message}</p>}
      <section className="glass space-y-3 p-5">
        <h2 className="text-xl font-semibold">Execution status</h2>
        {status ? (
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {rows.map(([label, value]) => (
              <div key={label}>
                <dt className="text-sm text-muted-foreground">{label}</dt>
                <dd className="font-semibold">{value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>Loading status…</p>
        )}
        <button
          type="button"
          className={buttonClass('primary')}
          disabled={running || !!status?.lease_active}
          onClick={() => void runBatch()}
        >
          {running ? 'Running bounded batch…' : 'Run bounded ingestion batch'}
        </button>
      </section>
    </main>
  );
}
