'use client';

import { useEffect, useState } from 'react';
import { buttonClass } from '@/components/ui/button';
import { PageHeading } from '@/components/ui/workspace';
import { accountRequest, AccountError, refreshSession } from '@/features/account/client';
import type { UserAccount } from '@/features/account/types';
import { closingDate } from '@/features/tenders/catalog';

export type FailedSample = {
  reference_number: string;
  error_code: string;
  url: string;
};

export type IngestionStatus = {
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
  budget_exhausted?: boolean;
  recent_errors?: Record<string, number>;
  failed_samples?: FailedSample[];
};

export type RunDelta = {
  pendingBefore: number;
  pendingAfter: number;
  failedBefore: number;
  failedAfter: number;
  acquired: number;
};

export const MAX_SEQUENTIAL_RUNS = 5;

export function guidanceForError(code: string): string {
  switch (code) {
    case 'rate_limited':
    case 'daily_request_budget':
    case 'batch_document_budget':
    case 'batch_byte_budget':
      return 'Wait for the UTC day reset or raise the approved GeM request budget.';
    case 'unverified_reference':
      return 'Document URL is not marked linked or observed in listing metadata.';
    case 'empty_document':
    case 'invalid_pdf':
      return 'Source returned an empty or invalid PDF body for this reference.';
    case 'access_restricted':
      return 'Source blocked or redirected the download. Retry after authorization checks.';
    case 'unavailable':
    case 'network_error':
    case 'document_transport_failed':
      return 'Transient transport failure. Retry after the next budget window.';
    default:
      return 'Inspect acquisition logs and retry after the next bounded run.';
  }
}

export function shouldStopSequentialRuns(options: {
  runsCompleted: number;
  maxRuns: number;
  pendingDownloads: number;
  budgetExhausted: boolean;
  leaseConflict: boolean;
  acquired: number;
  pendingReduced: boolean;
}): string | null {
  if (options.leaseConflict) return 'Stopped: another ingestion cycle holds the lease.';
  if (options.budgetExhausted) return 'Stopped: daily GeM request budget is exhausted.';
  if (options.pendingDownloads <= 0) return 'Stopped: pending downloads cleared.';
  if (options.runsCompleted >= options.maxRuns) {
    return `Stopped: reached the max of ${options.maxRuns} sequential runs.`;
  }
  if (options.runsCompleted > 0 && options.acquired === 0 && !options.pendingReduced) {
    return 'Stopped: last run made no queue progress.';
  }
  return null;
}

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

function acquiredFromRun(payload: Record<string, unknown> | null): number {
  if (!payload) return 0;
  const value = payload.acquired;
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}

export function IngestionAdmin() {
  const [user, setUser] = useState<UserAccount | null>(null);
  const [status, setStatus] = useState<IngestionStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [delta, setDelta] = useState<RunDelta | null>(null);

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

  async function executeRun(previous: IngestionStatus): Promise<{
    status: IngestionStatus;
    leaseConflict: boolean;
    acquired: number;
  }> {
    const response = await ingestionFetch('run', 'POST');
    if (response.status === 409) {
      const next = await loadStatus();
      return { status: next, leaseConflict: true, acquired: 0 };
    }
    if (!response.ok) throw new AccountError(response.status);
    const body = (await response.json()) as Record<string, unknown>;
    const next = await loadStatus();
    const acquired = acquiredFromRun(body);
    setDelta({
      pendingBefore: previous.pending_downloads,
      pendingAfter: next.pending_downloads,
      failedBefore: previous.failed_downloads,
      failedAfter: next.failed_downloads,
      acquired,
    });
    return { status: next, leaseConflict: false, acquired };
  }

  async function runBatch() {
    if (!status) return;
    setRunning(true);
    setMessage(null);
    setError(null);
    try {
      const result = await executeRun(status);
      setStatus(result.status);
      if (result.leaseConflict) {
        setMessage('Another ingestion cycle still holds the lease.');
      } else {
        setMessage(
          `Bounded ingestion cycle completed. Acquired ${result.acquired} document(s).`,
        );
      }
    } catch (failure) {
      setError(
        failure instanceof AccountError ? failure.message : 'Bounded ingestion cycle failed.',
      );
    } finally {
      setRunning(false);
    }
  }

  async function runUntilDrained() {
    if (!status) return;
    setRunning(true);
    setMessage(null);
    setError(null);
    let current = status;
    let runsCompleted = 0;
    try {
      while (true) {
        const stop = shouldStopSequentialRuns({
          runsCompleted,
          maxRuns: MAX_SEQUENTIAL_RUNS,
          pendingDownloads: current.pending_downloads,
          budgetExhausted: Boolean(current.budget_exhausted),
          leaseConflict: false,
          acquired: 0,
          pendingReduced: true,
        });
        if (stop) {
          setMessage(stop);
          break;
        }
        const pendingBefore = current.pending_downloads;
        const result = await executeRun(current);
        current = result.status;
        setStatus(current);
        runsCompleted += 1;
        const pendingReduced = current.pending_downloads < pendingBefore;
        const afterStop = shouldStopSequentialRuns({
          runsCompleted,
          maxRuns: MAX_SEQUENTIAL_RUNS,
          pendingDownloads: current.pending_downloads,
          budgetExhausted: Boolean(current.budget_exhausted),
          leaseConflict: result.leaseConflict,
          acquired: result.acquired,
          pendingReduced,
        });
        if (afterStop) {
          setMessage(
            `${afterStop} Completed ${runsCompleted} run(s); pending now ${current.pending_downloads}.`,
          );
          break;
        }
      }
    } catch (failure) {
      setError(
        failure instanceof AccountError
          ? failure.message
          : 'Sequential ingestion runs failed.',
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
  const recentErrors = status?.recent_errors ?? {};
  const failedSamples = status?.failed_samples ?? [];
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
        ['Budget exhausted', status.budget_exhausted ? 'Yes' : 'No'],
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
        {delta && (
          <p aria-live="polite">
            Last run delta: pending {delta.pendingBefore} → {delta.pendingAfter}, failed{' '}
            {delta.failedBefore} → {delta.failedAfter}, acquired {delta.acquired}.
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            className={buttonClass('primary')}
            disabled={running || !!status?.lease_active || !!status?.budget_exhausted}
            onClick={() => void runBatch()}
          >
            {running ? 'Running bounded batch…' : 'Run bounded ingestion batch'}
          </button>
          <button
            type="button"
            className={buttonClass('secondary')}
            disabled={
              running ||
              !!status?.lease_active ||
              !!status?.budget_exhausted ||
              (status?.pending_downloads ?? 0) <= 0
            }
            onClick={() => void runUntilDrained()}
          >
            {running
              ? 'Draining queue…'
              : `Run until drained (max ${MAX_SEQUENTIAL_RUNS})`}
          </button>
        </div>
        {status?.budget_exhausted && (
          <p role="status">
            Daily GeM request budget is exhausted. Wait for the UTC reset or raise
            GEM_APPROVED_REQUESTS_PER_DAY for the demo environment.
          </p>
        )}
      </section>
      {status && (status.failed_downloads > 0 || Object.keys(recentErrors).length > 0) && (
        <section className="glass space-y-3 p-5" aria-label="Failure breakdown">
          <h2 className="text-xl font-semibold">Failure breakdown</h2>
          {Object.keys(recentErrors).length > 0 ? (
            <ul>
              {Object.entries(recentErrors).map(([code, count]) => (
                <li key={code}>
                  <strong>{code.replaceAll('_', ' ')}</strong> · {count}
                  <div className="text-sm text-muted-foreground">{guidanceForError(code)}</div>
                </li>
              ))}
            </ul>
          ) : (
            <p>No recent error codes recorded.</p>
          )}
          {failedSamples.length > 0 && (
            <div>
              <h3 className="font-semibold">Recent failed references</h3>
              <ul>
                {failedSamples.map((sample) => (
                  <li key={sample.url}>
                    {sample.reference_number} · {sample.error_code.replaceAll('_', ' ')}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
