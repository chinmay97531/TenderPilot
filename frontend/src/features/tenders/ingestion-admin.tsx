'use client';

import { Play, ToggleRight } from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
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

export type IndexFailureSample = {
  reference_number: string;
  error_code: string;
  status: string;
  version_id: string;
};

export type IngestionStatus = {
  health?: string;
  timestamps?: Record<string, string | null>;
  storage_backend?: string;
  verified_links?: number;
  unverified_links?: number;
  auction_verification_enabled?: boolean;
  ocr_required?: number;
  failed_extraction?: number;
  embedding_enabled?: boolean;
  cooldown_until?: string | null;
  execution_mode: string;
  document_limit: number;
  time_budget_seconds: number;
  fetch_data: boolean;
  gem_live_authorized: boolean;
  gem_budget_ready: boolean;
  lease_active: boolean;
  lease_owner: string | null;
  lease_until: string | null;
  listing_history?: Array<{
    created_at: string;
    finished_at: string | null;
    status: string;
    records_seen: number;
    records_failed: number;
    error_code?: string | null;
    transport_detail?: string | null;
  }>;
  last_run: Record<string, unknown> | null;
  last_coordinated: string | null;
  remaining_documents: number;
  pending_downloads: number;
  failed_downloads: number;
  pending_extraction?: number;
  pending_embeddings: number;
  failed_embeddings?: number;
  quota_paused: boolean | null;
  embeddings_operator_paused?: boolean | null;
  daily_http_requests: number;
  daily_request_limit: number;
  pause_reason: string | null;
  acquisition_enabled: boolean;
  budget_exhausted?: boolean;
  recent_errors?: Record<string, number>;
  failed_samples?: FailedSample[];
  recent_index_errors?: Record<string, number>;
  failed_index_samples?: IndexFailureSample[];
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
    case 'connect_timeout':
      return 'GeM connection timed out. Check connectivity from the backend region.';
    case 'read_timeout':
      return 'GeM did not return data before the read deadline.';
    case 'pool_timeout':
      return 'Timed out waiting for a free HTTP connection.';
    case 'write_timeout':
      return 'Timed out sending the request to GeM.';
    case 'timeout':
      return 'GeM request timed out. The exact phase was not recorded.';
    case 'dns_error':
      return 'The backend could not resolve the GeM hostname.';
    case 'tls_error':
    case 'tls_certificate_error':
      return 'GeM TLS negotiation or certificate verification failed. Check trust settings.';
    case 'embedding_budget_unavailable':
      return 'Unable to verify the Gemini budget. Check Valkey connectivity.';
    case 'source_paused':
      return 'GeM access is paused. Check the pause reason before retrying.';
    case 'network':
    case 'network_error':
      return 'Check network access from the backend to GeM.';
    case 'document_io_failure':
      return 'Check the writable serverless temporary directory and available space.';
    case 'storage_upload_failed':
    case 'storage_unavailable':
      return 'Check document bucket access, region and service availability.';
    case 'document_unavailable':
      return 'The source returned 404 or 410. Check the official notice for a replacement.';
    case 'no_verified_links':
      return 'Only inferred URLs were found. Use an authorized source link or private PDF import.';
    case 'retry_not_before':
    case 'cooldown':
      return 'The last GeM batch was deferred during a source cooldown.';
    case 'run_in_progress':
      return 'An existing GeM listing job is still running.';
    case 'rate_limited':
      return 'Wait for the source cooldown before retrying.';
    case 'daily_request_budget':
      return 'Wait for the UTC day reset.';
    case 'batch_document_budget':
    case 'batch_byte_budget':
      return 'Wait for the next four-hour window. Check the approved byte and document limits.';
    case 'auction_reference_missing':
      return 'The first PDF page has no readable auction reference. Check the official document or obtain a searchable copy.';
    case 'auction_reference_mismatch':
      return 'The PDF cover identifies a different auction or lists conflicting auctions. The PDF was rejected.';
    case 'auction_listing_changed':
      return 'The listing changed during verification. Review the current GeM reference.';
    case 'unverified_reference':
      return 'Document URL is not marked linked or observed in listing metadata.';
    case 'empty_document':
    case 'invalid_pdf':
      return 'Source returned an empty or invalid PDF body for this reference.';
    case 'missing_csrf':
      return 'GeM did not return a recognized session token.';
    case 'ambiguous_csrf':
      return 'GeM returned conflicting session tokens.';
    case 'access_disabled':
    case 'source_disabled':
      return 'Check GeM authorization, source settings and approved request limits.';
    case 'state_changed':
      return 'Review the current GeM pause before retrying.';
    case 'access_restricted':
      return 'Source blocked or redirected the download. Retry after authorization checks.';
    case 'unavailable':
    case 'document_transport_failed':
      return 'Transient transport failure. Retry after the next budget window.';
    case 'embedding_rate_limit':
      return 'Gemini embedding quota paused. Wait for the provider retry window, then start embeddings again.';
    case 'embedding_transport':
    case 'embedding_unavailable':
      return 'Embedding provider transport failed. Retry the embeddings-only run shortly.';
    case 'embedding_rejected':
    case 'invalid_embeddings':
      return 'Embedding provider rejected the request. Check model and dimension settings.';
    case 'embeddings_disabled':
      return 'RAG embeddings are disabled in configuration.';
    case 'operator_paused':
      return 'Embeddings paused to conserve Gemini credits. Resume when ready.';
    default:
      return 'Inspect acquisition logs and retry after the next bounded run.';
  }
}

export function geminiEmbedAvailability(status: IngestionStatus): string {
  if (status.embeddings_operator_paused) return 'Operator paused';
  if (status.quota_paused === null) return 'Unavailable';
  if (status.quota_paused) return 'Provider quota paused';
  return 'Available';
}

export function gemResumeBlock(status: IngestionStatus): string | null {
  if (!['missing_csrf', 'ambiguous_csrf'].includes(status.pause_reason ?? ''))
    return 'This pause requires operator review. The session check cannot lift it.';
  if (!status.fetch_data || !status.gem_live_authorized || !status.gem_budget_ready)
    return guidanceForError('access_disabled');
  if (status.lease_active) return 'Another ingestion cycle holds the lease.';
  if (status.budget_exhausted) return guidanceForError('daily_request_budget');
  if (status.cooldown_until) return 'Wait until the GeM cooldown ends before checking again.';
  return null;
}

export function canStartEmbeddings(status: IngestionStatus | null, running: boolean): boolean {
  if (!status || running || status.lease_active) return false;
  if (status.quota_paused || status.embeddings_operator_paused) return false;
  const pendingExtract = status.pending_extraction ?? 0;
  return status.pending_embeddings > 0 || pendingExtract > 0;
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

async function ingestionFetch(
  path:
    | 'status'
    | 'fetch'
    | 'retry'
    | 'backfill'
    | 'run'
    | 'embed'
    | 'pause-embeddings'
    | 'resume-gem'
    | 'resume-embeddings',
  method: 'GET' | 'POST',
) {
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

export function runWarning(run: Record<string, unknown> | null | undefined): string | null {
  if (!run) return null;
  const issues: string[] = [];
  if (typeof run.listing_error === 'string') {
    const deferred =
      run.listing_error === 'retry_not_before' || run.listing_error === 'run_in_progress';
    issues.push((deferred ? '' : 'GeM listing failed. ') + guidanceForError(run.listing_error));
  }
  if (typeof run.index_error === 'string') {
    issues.push(guidanceForError(run.index_error));
  }
  if (Array.isArray(run.stages)) {
    const blocked = run.stages.find((stage) => stage.stage === 'acquire')?.blocked;
    if (typeof blocked === 'string') issues.push(guidanceForError(blocked));
  }
  if (issues.length) return [...new Set(issues)].join(' ');
  if (run.stop_reason === 'acquisition_disabled')
    return 'GeM fetching is disabled. Check authorization, budgets and S3.';
  if (run.status === 'partial' || run.status === 'failed' || run.status === 'time_budget') {
    return 'Ingestion stopped early. Check the last run status and queues.';
  }
  return null;
}

function acquiredFromRun(payload: Record<string, unknown> | null): number {
  if (!payload) return 0;
  const value = payload.acquired;
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}

function countFromRun(payload: Record<string, unknown> | null, key: string): number {
  if (!payload) return 0;
  const value = payload[key];
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}

type Stage = {
  stage: string;
  status?: string;
  result?: Record<string, unknown>;
  documents?: number;
  attempts?: number;
  duplicates?: number;
  failed?: number;
  retry?: number;
  ocr?: number;
  restricted?: number;
  unavailable?: number;
  errors?: Record<string, number>;
};

export function RunStages({ run }: { run: Record<string, unknown> }) {
  if (!Array.isArray(run.stages)) return null;
  const stages: Stage[] = run.stages;
  const find = (name: string) => stages.find((s) => s.stage === name);
  const listing = find('coordinate')?.result ?? find('snapshot')?.result;
  const download = find('acquire'),
    extraction = find('extract'),
    index = find('index');
  const backfill = find('backfill')?.result;
  const retry = find('retry')?.result;
  const panels = [
    {
      name: 'Metadata',
      state:
        run.listing_error === 'retry_not_before'
          ? 'deferred'
          : (listing?.status ?? (listing ? 'snapshot' : 'skipped')),
      counts: [
        ['Tenders seen', listing?.records_fetched ?? listing?.seen],
        ['Inserted', listing?.inserted],
        ['Updated', listing?.updated],
        ['Invalid', listing?.invalid_records],
      ],
    },
    {
      name: 'Documents',
      state: download?.status,
      counts: [
        ['References discovered', listing?.discovered ?? backfill?.documents],
        ['Already stored', listing?.already_stored],
        ['Unverified', listing?.unverified],
        ['Backfill queued', backfill?.queued ?? listing?.queued],
        ['Requeued', retry?.retry_download],
        ['Claims', download?.attempts],
        ['Downloaded', download?.documents],
        ['Duplicate bodies', download?.duplicates],
        ['Restricted', download?.restricted],
        ['Unavailable', download?.unavailable],
        ['Retry scheduled', download?.retry],
        ['Failed', download?.failed],
      ],
    },
    {
      name: 'Extraction',
      state: extraction?.status,
      counts: [
        ['Extracted', extraction?.documents],
        ['Requires OCR', extraction?.ocr],
        ['Requeued', retry?.retry_extract],
        ['Retry scheduled', extraction?.retry],
        ['Failed', extraction?.failed],
      ],
    },
    {
      name: 'Indexing',
      state: index?.status,
      counts: [
        ['Indexed', index?.documents],
        ['Missing jobs queued', backfill?.missing_index],
        ['Requeued', retry?.retry_index],
        ['Retry scheduled', index?.retry],
        ['Failed', index?.failed],
      ],
    },
  ];
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">Last batch · {String(run.mode ?? 'run')}</h2>
      {typeof listing?.transport_detail === 'string' && (
        <p>GeM connection · {listing.transport_detail}</p>
      )}
      <div
        className={
          run.mode === 'fetch'
            ? 'grid gap-4 sm:grid-cols-2'
            : 'grid gap-4 sm:grid-cols-2 lg:grid-cols-4'
        }
      >
        {(run.mode === 'fetch' ? panels.slice(0, 2) : panels).map((panel) => (
          <div key={panel.name} className="min-w-0">
            <h3 className="font-semibold">{panel.name}</h3>
            <p className="text-sm text-muted-foreground break-words">
              {String(panel.state ?? 'No result').replaceAll('_', ' ')}
            </p>
            <dl>
              {panel.counts.map(
                ([label, count]) =>
                  typeof count === 'number' && (
                    <div className="flex justify-between gap-2 text-sm" key={String(label)}>
                      <dt>{String(label)}</dt>
                      <dd className="font-mono">{count}</dd>
                    </div>
                  ),
              )}
            </dl>
          </div>
        ))}
      </div>
      {stages.flatMap((stage) =>
        Object.entries(stage.errors ?? {}).map(([code, count]) => (
          <p className="text-sm" key={stage.stage + code}>
            {stage.stage} · {code} × {count} · {guidanceForError(code)}
          </p>
        )),
      )}
    </section>
  );
}

export function IngestionAdmin() {
  const [user, setUser] = useState<UserAccount | null>(null);
  const [status, setStatus] = useState<IngestionStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [batchRunning, setRunning] = useState(false);
  const [checkingGem, setCheckingGem] = useState(false);
  const running = batchRunning || checkingGem;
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
          failure instanceof AccountError ? failure.message : 'Unable to load ingestion status.',
        );
      });
  }, []);

  // Refresh only the local status at expiry. Never start another fetch on a timer.
  useEffect(() => {
    if (running) return;
    const expiry = Math.min(
      ...[status?.cooldown_until, status?.lease_until].flatMap((value) =>
        value ? [Date.parse(value)] : [],
      ),
    );
    const delay = expiry - Date.now();
    if (!Number.isFinite(delay)) return;
    let cancelled = false;
    const timer = window.setTimeout(
      () => {
        void loadStatus()
          .then((next) => {
            if (!cancelled) setStatus(next);
          })
          .catch(() => {
            if (!cancelled) setError('Refresh the page to check GeM status.');
          });
      },
      Math.min(2_147_483_647, Math.max(1000, delay + 500)),
    );
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [status?.cooldown_until, status?.lease_until, running]);

  async function executeRun(
    previous: IngestionStatus,
    action: 'run' | 'fetch' | 'backfill' | 'retry' = 'run',
  ): Promise<{
    status: IngestionStatus;
    leaseConflict: boolean;
    warning: string | null;
    acquired: number;
  }> {
    const response = await ingestionFetch(action, 'POST');
    if (response.status === 409) {
      const next = await loadStatus();
      return { status: next, leaseConflict: true, warning: null, acquired: 0 };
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
    return { status: next, leaseConflict: false, warning: runWarning(body), acquired };
  }

  async function resumeGem() {
    if (!status || running || gemResumeBlock(status)) return;
    if (
      !window.confirm(
        'Confirm GeM access is permitted. Check a fresh session against the shared request budget? This will not download PDFs.',
      )
    )
      return;
    setCheckingGem(true);
    setMessage(null);
    setError(null);
    try {
      const response = await ingestionFetch('resume-gem', 'POST');
      if (!response.ok && response.status !== 409) throw new AccountError(response.status);
      const result = await response.json();
      const next = await loadStatus();
      setStatus(next);
      if (response.status === 409) {
        setMessage('Another ingestion cycle holds the lease. Check again after it finishes.');
      } else if (result.status === 'resumed' && !next.pause_reason) {
        setMessage(
          'GeM session verified. Fetching resumed. Use Backfill missing documents for existing listings or Fetch GeM documents only for new listings.',
        );
      } else if (result.status === 'already_active' && !next.pause_reason) {
        setMessage('GeM fetching is already active.');
      } else {
        setError(
          'GeM fetching did not resume. ' +
            guidanceForError(result.error ?? next.pause_reason ?? 'state_changed'),
        );
      }
    } catch (failure) {
      setError(
        failure instanceof AccountError
          ? failure.message
          : 'Unable to confirm GeM status. Refresh before retrying.',
      );
    } finally {
      setCheckingGem(false);
    }
  }

  async function runBatch(action: 'run' | 'fetch' | 'retry' | 'backfill' = 'run') {
    if (!status) return;
    setRunning(true);
    setMessage(null);
    setError(null);
    try {
      const result = await executeRun(status, action);
      setStatus(result.status);
      if (result.leaseConflict) {
        setMessage('Another ingestion cycle still holds the lease.');
      } else if (result.warning) {
        setMessage(result.warning);
      } else if (action === 'fetch') {
        setMessage(
          result.acquired
            ? `Stored ${result.acquired} GeM PDF(s). Extraction remains queued.`
            : 'No new GeM PDFs stored. Check listing results and verified links.',
        );
      } else {
        setMessage(`Bounded ingestion cycle completed. Acquired ${result.acquired} document(s).`);
      }
    } catch (failure) {
      setError(
        failure instanceof AccountError ? failure.message : 'Bounded ingestion cycle failed.',
      );
    } finally {
      setRunning(false);
    }
  }

  async function runEmbeddings() {
    if (!status) return;
    setRunning(true);
    setMessage(null);
    setError(null);
    try {
      const response = await ingestionFetch('embed', 'POST');
      if (response.status === 409) {
        setStatus(await loadStatus());
        setMessage('Another ingestion cycle still holds the lease.');
        return;
      }
      if (!response.ok) throw new AccountError(response.status);
      const body = (await response.json()) as Record<string, unknown>;
      const next = await loadStatus();
      setStatus(next);
      const indexed = countFromRun(body, 'indexed');
      const extracted = countFromRun(body, 'extracted');
      const stop = typeof body.stop_reason === 'string' ? body.stop_reason : 'completed';
      if (stop === 'operator_paused' || next.embeddings_operator_paused) {
        setMessage(guidanceForError('operator_paused'));
      } else if (stop === 'embedding_rate_limit' || next.quota_paused) {
        setMessage(
          `Embeddings paused by Gemini quota after indexing ${indexed} document(s). Extracted ${extracted}.`,
        );
      } else if (stop === 'embeddings_disabled') {
        setMessage('Embeddings are disabled in configuration.');
      } else {
        setMessage(
          `Embeddings cycle finished (${stop}). Indexed ${indexed}, extracted ${extracted}. Pending now ${next.pending_embeddings}.`,
        );
      }
    } catch (failure) {
      setError(failure instanceof AccountError ? failure.message : 'Embeddings cycle failed.');
    } finally {
      setRunning(false);
    }
  }

  async function toggleOperatorPause() {
    if (!status) return;
    const action = status.embeddings_operator_paused ? 'resume-embeddings' : 'pause-embeddings';
    setRunning(true);
    setMessage(null);
    setError(null);
    try {
      const response = await ingestionFetch(action, 'POST');
      if (!response.ok) throw new AccountError(response.status);
      const next = await loadStatus();
      setStatus(next);
      setMessage(
        next.embeddings_operator_paused
          ? guidanceForError('operator_paused')
          : 'Gemini embeddings resumed. Start embeddings when ready.',
      );
    } catch (failure) {
      setError(
        failure instanceof AccountError
          ? failure.message
          : 'Unable to update Gemini embeddings pause.',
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
        if (result.warning) {
          setMessage(result.warning);
          break;
        }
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
        failure instanceof AccountError ? failure.message : 'Sequential ingestion runs failed.',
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
  const latestListing = status?.listing_history?.[0];
  const blocked =
    running ||
    !status ||
    status.lease_active ||
    status.budget_exhausted ||
    !!status.cooldown_until ||
    !!status.pause_reason;
  const resumeBlock = status?.pause_reason ? gemResumeBlock(status) : null;
  const warning = runWarning(lastRun);
  const recentErrors = status?.recent_errors ?? {};
  const failedSamples = status?.failed_samples ?? [];
  const recentIndexErrors = status?.recent_index_errors ?? {};
  const failedIndexSamples = status?.failed_index_samples ?? [];
  const showAcquisitionErrors =
    !!status && (status.failed_downloads > 0 || Object.keys(recentErrors).length > 0);
  const showIndexErrors =
    !!status &&
    ((status.failed_embeddings ?? 0) > 0 ||
      Object.keys(recentIndexErrors).length > 0 ||
      failedIndexSamples.length > 0 ||
      status.quota_paused === true ||
      status.embeddings_operator_paused === true);
  const rows = status
    ? [
        ['GeM health', status.health?.replaceAll('_', ' ') ?? 'Unknown'],
        ['Storage', status.storage_backend ?? 'Unknown'],
        ['Verified links', status.verified_links ?? '—'],
        ['Unverified active links', status.unverified_links ?? '—'],
        ['Auction PDF verification', status.auction_verification_enabled ? 'Enabled' : 'Off'],
        ['OCR required', status.ocr_required ?? '—'],
        ['Failed extractions', status.failed_extraction ?? '—'],
        [
          'Indexing enabled',
          status.embedding_enabled === undefined
            ? 'Unknown'
            : status.embedding_enabled
              ? 'Yes'
              : 'No',
        ],
        [
          'Cooldown until',
          status.cooldown_until
            ? new Date(status.cooldown_until).toLocaleString('en-IN', {
                timeZone: 'Asia/Kolkata',
                dateStyle: 'medium',
                timeStyle: 'medium',
              }) + ' IST'
            : 'None',
        ],
        ...Object.entries(status.timestamps ?? {}).map(([name, value]) => [
          'Last ' + name.replaceAll('_', ' '),
          value ? closingDate(value) : 'No record',
        ]),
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
        ['Pending extraction', status.pending_extraction ?? 0],
        ['Pending embeddings', status.pending_embeddings],
        ['Failed embeddings', status.failed_embeddings ?? 0],
        ['Requests today (UTC)', `${status.daily_http_requests} / ${status.daily_request_limit}`],
        ['Gemini embeddings', geminiEmbedAvailability(status)],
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
      {(message || warning) && <p role="status">{message || warning}</p>}
      {status?.pause_reason && (
        <div className="space-y-3 rounded-xl border p-4">
          <h3 className="font-semibold">GeM fetching paused</h3>
          <p id="gem-resume-help">
            {status.pause_reason === 'operator_paused'
              ? 'An operator paused GeM fetching.'
              : guidanceForError(status.pause_reason)}{' '}
            {resumeBlock ??
              'Check a fresh session before resuming. This uses the shared request budget and leaves pending jobs unchanged.'}
          </p>
          <button
            type="button"
            className={buttonClass('primary')}
            disabled={running || !!resumeBlock}
            aria-describedby="gem-resume-help"
            onClick={() => void resumeGem()}
          >
            {checkingGem ? 'Checking the GeM session…' : 'Resume GeM fetching'}
          </button>
        </div>
      )}
      {batchRunning ? (
        <LoadingState layout="table" label="Waiting for bounded job results…" />
      ) : (
        lastRun && <RunStages run={lastRun} />
      )}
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
          <LoadingState layout="table" label="Loading status…" />
        )}
        {latestListing?.error_code &&
          latestListing.records_seen === 0 &&
          status?.pending_downloads === 0 && (
            <p>
              Last listing returned no records. No PDFs are queued. Last listing issue ·{' '}
              {latestListing.transport_detail ?? latestListing.error_code}
            </p>
          )}
        {status && !status.acquisition_enabled && (
          <p>
            PDF acquisition is disabled. Check source authorization, approved budgets and S3
            storage.
          </p>
        )}
        {!!status?.unverified_links && (
          <p>
            {status.auction_verification_enabled
              ? 'Backfill missing documents checks eligible reverse-auction PDFs against the auction number on the first page. Only matches proceed to extraction.'
              : 'Inferred links are skipped. Enable GEM_VERIFY_AUCTION_PDFS on the backend only with permission to check reverse-auction PDFs.'}
          </p>
        )}
        <p className="text-sm text-muted-foreground">
          Backfill and retry use stored GeM listings and process due jobs within the limit per
          stage. They never lift a source pause.
        </p>
        {status?.listing_history && (
          <details>
            <summary className="cursor-pointer">Recent GeM listing jobs</summary>
            {status.listing_history.length === 0 && <p>No listing jobs recorded.</p>}
            <ol>
              {status.listing_history.map((job, index) => (
                <li key={job.created_at + index} className="py-1 text-sm">
                  {closingDate(job.created_at)} ·{' '}
                  {job.status === 'succeeded' && job.records_failed > 0 ? 'partial' : job.status} ·{' '}
                  {job.records_seen} seen · {job.records_failed} failed
                  {job.error_code && (
                    <>
                      {' '}
                      · {job.error_code} {job.transport_detail} · {guidanceForError(job.error_code)}
                    </>
                  )}
                  {job.finished_at && <> · finished {closingDate(job.finished_at)}</>}
                </li>
              ))}
            </ol>
          </details>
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
            disabled={blocked || !status?.acquisition_enabled}
            onClick={() => void runBatch('fetch')}
          >
            Fetch GeM documents only
          </button>
          <button
            type="button"
            className={buttonClass('secondary')}
            disabled={blocked}
            onClick={() => void runBatch()}
          >
            <Play size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {batchRunning ? 'Running bounded batch…' : 'Run bounded ingestion batch'}
          </button>
          {(['backfill', 'retry'] as const).map((action) => (
            <button
              key={action}
              type="button"
              className={buttonClass('secondary')}
              disabled={blocked || !status?.acquisition_enabled}
              onClick={() => void runBatch(action)}
            >
              {action === 'backfill' ? 'Backfill missing documents' : 'Retry transient failures'}
            </button>
          ))}
          <button
            type="button"
            className={buttonClass('secondary')}
            disabled={blocked || (status?.pending_downloads ?? 0) <= 0}
            onClick={() => void runUntilDrained()}
          >
            <Play size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {batchRunning ? 'Draining queue…' : `Run until drained (max ${MAX_SEQUENTIAL_RUNS})`}
          </button>
          <button
            type="button"
            className={buttonClass('secondary')}
            disabled={!canStartEmbeddings(status, running)}
            onClick={() => void runEmbeddings()}
          >
            <Play size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {batchRunning ? 'Running embeddings…' : 'Start embeddings'}
          </button>
          <button
            type="button"
            className={buttonClass('secondary')}
            disabled={running || !status}
            onClick={() => void toggleOperatorPause()}
          >
            <ToggleRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {status?.embeddings_operator_paused
              ? 'Resume Gemini embeddings'
              : 'Pause Gemini embeddings'}
          </button>
        </div>
        {status?.budget_exhausted && (
          <p role="status">
            Daily GeM request budget is exhausted. Wait for the UTC reset or raise
            GEM_APPROVED_REQUESTS_PER_DAY for the demo environment.
          </p>
        )}
        {status?.embeddings_operator_paused && (
          <p role="status">{guidanceForError('operator_paused')}</p>
        )}
        {status?.quota_paused && !status.embeddings_operator_paused && (
          <p role="status">
            Gemini embedding quota paused. Start embeddings again after the provider retry window.
          </p>
        )}
      </section>
      {showAcquisitionErrors && (
        <section className="glass space-y-3 p-5" aria-label="Download failure breakdown">
          <h2 className="text-xl font-semibold">Download failures</h2>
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
            <p>No recent download error codes recorded.</p>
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
      {showIndexErrors && (
        <section className="glass space-y-3 p-5" aria-label="Embedding failure breakdown">
          <h2 className="text-xl font-semibold">Embedding failures</h2>
          {status?.embeddings_operator_paused && (
            <p role="status">{guidanceForError('operator_paused')}</p>
          )}
          {status?.quota_paused && !status.embeddings_operator_paused && (
            <p role="status">{guidanceForError('embedding_rate_limit')}</p>
          )}
          {Object.keys(recentIndexErrors).length > 0 ? (
            <ul>
              {Object.entries(recentIndexErrors).map(([code, count]) => (
                <li key={code}>
                  <strong>{code.replaceAll('_', ' ')}</strong> · {count}
                  <div className="text-sm text-muted-foreground">{guidanceForError(code)}</div>
                </li>
              ))}
            </ul>
          ) : (
            <p>No recent embedding error codes recorded.</p>
          )}
          {failedIndexSamples.length > 0 && (
            <div>
              <h3 className="font-semibold">Recent index issues</h3>
              <ul>
                {failedIndexSamples.map((sample) => (
                  <li key={sample.version_id}>
                    {sample.reference_number} · {sample.error_code.replaceAll('_', ' ')} ·{' '}
                    {sample.status}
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
