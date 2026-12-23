import { ArrowRight, ToggleRight, RefreshCw } from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
import { PageHeading } from '@/components/ui/workspace';
import Link from 'next/link';
import { buttonClass } from '@/components/ui/button';
import { developmentClient } from '@/features/tenders/catalog-api';
import { closingDate } from '@/features/tenders/catalog';
import { ingestionMonitor } from '@/features/tenders/ingestion-monitor';
import { analysisMetrics } from '@/features/tenders/analysis';
import { acquisitionMetrics, metrics } from '@/features/tenders/documents';
import { Suspense } from 'react';
import { apiFailure } from '@/lib/api-client';

const issueLabels = {
  rate_limited: 'Rate limited',
  invalid_records: 'Invalid records',
  run_error: 'Run failed',
};

async function AcquisitionPanel() {
  const get = await developmentClient();
  let data;
  try {
    data = await get('development/document-acquisition-metrics', acquisitionMetrics);
  } catch (error) {
    return (
      <p role="alert">
        {apiFailure(error, 'Document acquisition metrics are temporarily unavailable.')}
      </p>
    );
  }
  const seen = (date: string | null | undefined) => (date ? closingDate(date) : 'No observation');
  const lastRun = data.last_serverless_run;
  const counts = [
    ['Execution mode', data.execution_mode],
    ['Serverless document limit', data.serverless_document_limit],
    ['Serverless time budget (s)', data.serverless_time_budget_seconds],
    ['Lease active', data.lease_active ? 'Yes' : 'No'],
    ['Tenders', data.tenders],
    ['Discovered documents', data.discovered],
    ['Verified GeM references', data.verified_references],
    ['Remaining eligible documents', data.eligible_remaining],
    ['Searchable documents', data.searchable_documents],
    ['GeM HTTP request reservations', data.total_http_requests],
    ['Requests today (UTC)', `${data.daily_http_requests} / ${data.daily_request_limit}`],
    ['Last coordinator execution', seen(data.last_coordinated)],
    ['Next coordinator execution (estimated)', seen(data.next_scheduled)],
    [
      'Last serverless run',
      lastRun && typeof lastRun.finished_at === 'string'
        ? closingDate(lastRun.finished_at)
        : 'None',
    ],
    [
      'Last serverless status',
      lastRun && typeof lastRun.stop_reason === 'string' ? lastRun.stop_reason : 'None',
    ],

    ['Pending downloads', data.pending_downloads],
    ['Download attempts reserved', data.download_requests],
    ['Successful storage operations', data.stored_payloads],
    ['Downloaded by pipeline', data.downloaded],
    ['Failed downloads', data.failed_downloads],
    ['Stored S3 PDFs', data.stored_pdfs],
    ['Referenced S3 size', `${(data.stored_bytes / 1024 ** 2).toFixed(2)} MiB`],
    ['Extracted versions', data.extracted],
    ['Pending embeddings', data.pending_embeddings],
    ['Indexed versions', data.indexed],
    ['Searchable tenders', data.searchable_tenders],
    ['Last synchronization', seen(data.last_sync)],
    ['Last worker activity', seen(data.last_worker)],
    ['Last scheduled job observed', seen(data.last_scheduled)],
    ['Next permitted request', seen(data.next_request)],
    [
      'Gemini quota',
      data.quota_paused === null ? 'Unavailable' : data.quota_paused ? 'Paused' : 'Available',
    ],
  ];
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">GeM document acquisition</h2>
      <p>
        {data.pause_reason
          ? `Paused · ${data.pause_reason.replaceAll('_', ' ')}`
          : data.enabled
            ? 'Enabled'
            : 'Disabled'}
      </p>
      {!data.lease_active && (
        <form method="post" action="/development/ingestion/run">
          <button className={buttonClass('primary')}>
            <ArrowRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" /> Run
            bounded ingestion batch
          </button>
        </form>
      )}
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {counts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {[
        ['Current batch', data.batch],
        ['Previous batch', data.previous_batch],
      ].map(
        ([label, batch]) =>
          batch &&
          typeof batch !== 'string' && (
            <div key={String(label)} className="space-y-1">
              <h3 className="font-semibold">{label as string}</h3>
              <p>
                {batch.documents} unique documents attempted · {batch.stored} new versions ·{' '}
                {batch.duplicates} duplicates · {batch.requests} HTTP requests reserved ·{' '}
                {(batch.reserved_bytes / 1024 ** 2).toFixed(2)} MiB reserved
              </p>
            </div>
          ),
      )}
      {data.enabled && (!data.pause_reason || data.pause_reason === 'operator_paused') && (
        <form
          method="post"
          action={'/development/ingestion/retry?action=' + (data.pause_reason ? 'resume' : 'pause')}
        >
          <button className={buttonClass('secondary')}>
            <ToggleRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {data.pause_reason ? 'Resume acquisition' : 'Pause acquisition'}
          </button>
        </form>
      )}
      {data.enabled && data.failed_downloads > 0 && (
        <form method="post" action="/development/ingestion/retry">
          <button className={buttonClass('secondary')}>
            <RefreshCw size={16} strokeWidth={1.8} aria-hidden className="action-glyph" /> Retry up
            to 10 failed downloads
          </button>
        </form>
      )}
      {Object.keys(data.recent_errors).length > 0 && (
        <ul aria-label="Download failure reasons">
          {Object.entries(data.recent_errors).map(([reason, count]) => (
            <li key={reason}>
              {reason.replaceAll('_', ' ')} · {count}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

async function ProcessingMetrics() {
  const get = await developmentClient();
  let data;
  try {
    data = await get('development/document-metrics', metrics);
  } catch (error) {
    return <p role="alert">{apiFailure(error, 'Document metrics are temporarily unavailable.')}</p>;
  }
  const counts = [
    ['Discovered references', data.discovered],
    ['Acquired documents', data.acquired],
    ['Queued versions', data.queued],
    ['Processing', data.processing],
    ['Extracted', data.completed],
    ['Partial', data.partial],
    ['Failed', data.failed],
    ['OCR required', data.ocr_required],
    ['Extracted pages', data.extracted_pages],
    [
      'Average processing',
      data.average_processing_seconds === null
        ? 'Unavailable'
        : data.average_processing_seconds.toFixed(2) + ' s',
    ],
    ['Next scheduled retry', data.next_retry_at ? closingDate(data.next_retry_at) : 'None'],
  ];
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">Document processing</h2>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {counts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

async function IntelligenceMetrics() {
  const get = await developmentClient();
  let data;
  try {
    data = await get('development/analysis-metrics', analysisMetrics);
  } catch {
    return <p role="alert">Analysis metrics are temporarily unavailable.</p>;
  }
  const numbers = [
    ['Total jobs', data.total],
    ['Queued', data.queued],
    ['Processing', data.processing],
    ['Completed', data.completed],
    ['Partial', data.partial],
    ['Failed', data.failed],
    ['Stale', data.stale],
    ['Reused analyses', data.reuse_count],
    ['Input tokens', data.input_tokens],
    ['Output tokens', data.output_tokens],
    ['Cached input tokens', data.cached_tokens],
    ['Requests', data.requests],
    ['Rejected findings', data.citation_failures],
    ['Estimated USD', data.estimated_cost ?? 'Unavailable'],
    [
      'Mean completed attempt duration',
      data.average_seconds === null ? 'Unavailable' : data.average_seconds.toFixed(2) + ' s',
    ],
  ];
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">AI analysis monitoring</h2>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {numbers.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
        {Object.entries(data.models).map(([name, count]) => (
          <div key={name}>
            <dt className="text-sm text-muted-foreground">{name}</dt>
            <dd>{count}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default async function Ingestion({ searchParams }: PageProps<'/development/ingestion'>) {
  const { page: raw, retry, batch } = await searchParams;
  const page =
    typeof raw === 'string' && /^\d{1,4}$/.test(raw) ? Math.min(5000, Number(raw) || 1) : 1;
  const get = await developmentClient();
  let monitor;
  let error;
  try {
    monitor = await get('development/ingestion?page=' + page, ingestionMonitor);
  } catch (issue) {
    error = apiFailure(issue, 'Ingestion history is temporarily unavailable.');
  }
  const pageHref = (number: number) => '/development/ingestion?page=' + number;

  return (
    <main id="main-content" className="shell space-y-6 py-8">
      <PageHeading className="glass workspace-welcome" title="Ingestion history" />
      {retry === 'queued' && (
        <p role="status">Retry requested. Monitor the pending downloads below.</p>
      )}
      {retry === 'paused' && <p role="status">GeM acquisition paused.</p>}
      {retry === 'resumed' && <p role="status">GeM acquisition resumed.</p>}
      {retry === 'failed' && <p role="alert">The acquisition operation could not be completed.</p>}
      {batch === 'completed' && <p role="status">Bounded ingestion cycle completed.</p>}
      {batch === 'busy' && <p role="status">Another ingestion cycle still holds the lease.</p>}
      {batch === 'failed' && (
        <p role="alert">The bounded ingestion cycle could not be completed.</p>
      )}
      <Suspense fallback={<LoadingState layout="table" label="Loading acquisition metrics…" />}>
        <AcquisitionPanel />
      </Suspense>
      <Suspense fallback={<LoadingState layout="table" label="Loading document metrics…" />}>
        <ProcessingMetrics />
      </Suspense>
      <Suspense fallback={<LoadingState layout="table" label="Loading analysis metrics…" />}>
        <IntelligenceMetrics />
      </Suspense>
      {error && (
        <div className="surface p-5">
          <p role="alert">{error}</p>
          <a href={pageHref(page)} className={buttonClass()}>
            Reload history
          </a>
        </div>
      )}
      {monitor && (
        <>
          <section aria-label="Configured sources" className="grid gap-3 sm:grid-cols-2">
            {monitor.sources.map((source) => (
              <article key={source.key} className="glass p-5">
                <h2 className="text-lg font-semibold">
                  {source.name} · {source.enabled ? 'Enabled' : 'Disabled'}
                </h2>
                <p>Last attempt · {closingDate(source.last_attempt)}</p>
                <p>Last success · {closingDate(source.last_success)}</p>
              </article>
            ))}
            {!monitor.sources.length && <p>No sources configured.</p>}
          </section>
          <h2 className="text-xl font-semibold">Recorded runs ({monitor.total})</h2>
          {!monitor.runs.length && <p className="surface p-5">No runs on this page.</p>}
          <ul className="grid gap-3 lg:grid-cols-2">
            {monitor.runs.map((run) => (
              <li key={run.id} className="surface p-5">
                <h3 className="font-semibold">
                  {run.source_key} · {run.status}
                </h3>
                <p className="text-sm text-muted-foreground">{closingDate(run.created_at)}</p>
                <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {[
                    ['Fetched', run.records_seen],
                    ['Inserted', run.records_inserted],
                    ['Updated', run.records_updated],
                    ['Skipped', run.records_skipped],
                    ['Unchanged', run.unchanged],
                    ['Duplicates', run.duplicates],
                    ['Invalid', run.records_failed],
                    ['Pages processed', run.pages_processed],
                    ['Last successful page', run.last_successful_page],
                    ['Checkpoint next page', run.next_page],
                    [
                      'Duration',
                      run.duration_seconds === null ? null : run.duration_seconds.toFixed(1) + ' s',
                    ],
                    [
                      'Retry after',
                      run.retry_not_before ? closingDate(run.retry_not_before) : null,
                    ],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-sm text-muted-foreground">{label}</dt>
                      <dd>{value ?? 'Unavailable'}</dd>
                    </div>
                  ))}
                </dl>
                {run.issue && <p className="mt-3">{issueLabels[run.issue]}</p>}
              </li>
            ))}
          </ul>
          {(page > 1 || page * monitor.page_size < monitor.total) && (
            <nav aria-label="Ingestion pages" className="flex items-center gap-3">
              {page > 1 && (
                <Link href={pageHref(page - 1)} className={buttonClass()}>
                  Previous page
                </Link>
              )}
              <span>Page {page}</span>
              {page < 5000 && page * monitor.page_size < monitor.total && (
                <Link href={pageHref(page + 1)} className={buttonClass()}>
                  Next page
                </Link>
              )}
            </nav>
          )}
          <p className="text-sm text-muted-foreground">
            Individual request failures and latency are unavailable in stored run history.
          </p>
        </>
      )}
    </main>
  );
}
