import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, test } from 'vitest';
import {
  canStartEmbeddings,
  gemResumeBlock,
  RunStages,
  runWarning,
  geminiEmbedAvailability,
  guidanceForError,
  MAX_SEQUENTIAL_RUNS,
  shouldStopSequentialRuns,
  type IngestionStatus,
} from './ingestion-admin';

function status(overrides: Partial<IngestionStatus> = {}): IngestionStatus {
  return {
    execution_mode: 'serverless',
    document_limit: 8,
    time_budget_seconds: 240,
    fetch_data: false,
    gem_live_authorized: false,
    gem_budget_ready: false,
    lease_active: false,
    lease_owner: null,
    lease_until: null,
    last_run: null,
    last_coordinated: null,
    remaining_documents: 0,
    pending_downloads: 0,
    failed_downloads: 0,
    pending_extraction: 0,
    pending_embeddings: 5,
    failed_embeddings: 0,
    quota_paused: false,
    embeddings_operator_paused: false,
    daily_http_requests: 0,
    daily_request_limit: 100,
    pause_reason: null,
    acquisition_enabled: false,
    budget_exhausted: true,
    ...overrides,
  };
}

describe('ingestion admin helpers', () => {
  test('allows a session check only for a permitted, idle CSRF pause', () => {
    const ready = status({
      fetch_data: true,
      gem_live_authorized: true,
      gem_budget_ready: true,
      budget_exhausted: false,
      pause_reason: 'missing_csrf',
    });
    expect(gemResumeBlock(ready)).toBeNull();
    expect(gemResumeBlock({ ...ready, pause_reason: 'ambiguous_csrf' })).toBeNull();
    expect(guidanceForError('missing_csrf')).toMatch(/session token/);
    for (const change of [
      { pause_reason: null },
      { pause_reason: 'access_restricted' },
      { pause_reason: 'operator_paused' },
      { fetch_data: false },
      { gem_live_authorized: false },
      { gem_budget_ready: false },
      { lease_active: true },
      { cooldown_until: 'later' },
      { budget_exhausted: true },
    ]) {
      expect(gemResumeBlock({ ...ready, ...change })).toBeTruthy();
    }
  });

  test('maps known failure codes to operator guidance', () => {
    expect(guidanceForError('auction_reference_missing')).toMatch(/first PDF page/i);
    expect(guidanceForError('auction_reference_mismatch')).toMatch(/rejected/i);
    expect(guidanceForError('auction_listing_changed')).toMatch(/listing changed/i);
    expect(guidanceForError('daily_request_budget')).toMatch(/UTC day reset/i);
    expect(guidanceForError('unverified_reference')).toMatch(/linked or observed/i);
    expect(guidanceForError('empty_document')).toMatch(/empty or invalid PDF/i);
    expect(guidanceForError('embedding_rate_limit')).toMatch(/Gemini embedding quota/i);
    expect(guidanceForError('operator_paused')).toMatch(/conserve Gemini credits/i);
    expect(guidanceForError('mystery_code')).toMatch(/Inspect acquisition logs/i);
  });

  test('enables embeddings when backlog exists and quota is open', () => {
    expect(canStartEmbeddings(status(), false)).toBe(true);
    expect(
      canStartEmbeddings(status({ pending_embeddings: 0, pending_extraction: 2 }), false),
    ).toBe(true);
    expect(canStartEmbeddings(status({ pending_embeddings: 0 }), false)).toBe(false);
    expect(canStartEmbeddings(status({ lease_active: true }), false)).toBe(false);
    expect(canStartEmbeddings(status({ quota_paused: true }), false)).toBe(false);
    expect(canStartEmbeddings(status({ embeddings_operator_paused: true }), false)).toBe(false);
    expect(canStartEmbeddings(status(), true)).toBe(false);
  });

  test('labels operator pause separately from provider quota', () => {
    expect(geminiEmbedAvailability(status())).toBe('Available');
    expect(geminiEmbedAvailability(status({ embeddings_operator_paused: true }))).toBe(
      'Operator paused',
    );
    expect(geminiEmbedAvailability(status({ quota_paused: true }))).toBe('Provider quota paused');
    expect(
      geminiEmbedAvailability(status({ embeddings_operator_paused: true, quota_paused: true })),
    ).toBe('Operator paused');
  });

  test('stops sequential runs on budget, empty queue, lease, or no progress', () => {
    expect(
      shouldStopSequentialRuns({
        runsCompleted: 0,
        maxRuns: MAX_SEQUENTIAL_RUNS,
        pendingDownloads: 4,
        budgetExhausted: true,
        leaseConflict: false,
        acquired: 0,
        pendingReduced: true,
      }),
    ).toMatch(/budget is exhausted/i);

    expect(
      shouldStopSequentialRuns({
        runsCompleted: 1,
        maxRuns: MAX_SEQUENTIAL_RUNS,
        pendingDownloads: 0,
        budgetExhausted: false,
        leaseConflict: false,
        acquired: 2,
        pendingReduced: true,
      }),
    ).toMatch(/pending downloads cleared/i);

    expect(
      shouldStopSequentialRuns({
        runsCompleted: 1,
        maxRuns: MAX_SEQUENTIAL_RUNS,
        pendingDownloads: 3,
        budgetExhausted: false,
        leaseConflict: true,
        acquired: 0,
        pendingReduced: false,
      }),
    ).toMatch(/holds the lease/i);

    expect(
      shouldStopSequentialRuns({
        runsCompleted: 2,
        maxRuns: MAX_SEQUENTIAL_RUNS,
        pendingDownloads: 3,
        budgetExhausted: false,
        leaseConflict: false,
        acquired: 0,
        pendingReduced: false,
      }),
    ).toMatch(/no queue progress/i);

    expect(
      shouldStopSequentialRuns({
        runsCompleted: MAX_SEQUENTIAL_RUNS,
        maxRuns: MAX_SEQUENTIAL_RUNS,
        pendingDownloads: 3,
        budgetExhausted: false,
        leaseConflict: false,
        acquired: 1,
        pendingReduced: true,
      }),
    ).toMatch(/max of/i);
  });
});

test('stage results distinguish attempts, stored PDFs, unavailable responses and OCR', () => {
  const html = renderToStaticMarkup(
    createElement(RunStages, {
      run: {
        stages: [
          {
            stage: 'coordinate',
            result: { status: 'succeeded', records_fetched: 4, discovered: 5, already_stored: 1 },
          },
          {
            stage: 'acquire',
            attempts: 4,
            documents: 3,
            unavailable: 1,
            errors: { document_unavailable: 1 },
            status: 'partial',
          },
          { stage: 'extract', documents: 2, ocr: 1, status: 'partial' },
          { stage: 'index', documents: 0, status: 'disabled' },
        ],
      },
    }),
  );
  for (const [label, n] of [
    ['Claims', 4],
    ['Downloaded', 3],
    ['Unavailable', 1],
    ['Extracted', 2],
    ['Requires OCR', 1],
    ['Indexed', 0],
  ]) {
    expect(html).toContain(label + '</dt><dd class="font-mono">' + n + '</dd>');
  }
  expect(html).toContain('404 or 410');
  expect(html).toContain('disabled');
});

test('a deferred listing with zero PDF attempts reports one cooldown, even on an older batch', () => {
  const run = {
    status: 'partial',
    listing_error: 'retry_not_before',
    stages: [
      { stage: 'coordinate', result: { status: 'failed' } },
      { stage: 'acquire', blocked: 'cooldown', attempts: 0 },
    ],
  };
  expect(runWarning(run)).toBe('The last GeM batch was deferred during a source cooldown.');
  const html = renderToStaticMarkup(createElement(RunStages, { run }));
  expect(html).toContain('deferred');
  expect(html).not.toContain('>failed<');
});

test('a fetch-only batch shows the failing request and only the two GeM stages', () => {
  const run = {
    mode: 'fetch',
    listing_error: 'network',
    stages: [
      {
        stage: 'coordinate',
        result: { status: 'failed', transport_detail: 'session GET · connection reset' },
      },
      { stage: 'acquire', attempts: 0, documents: 0 },
    ],
  };
  const html = renderToStaticMarkup(createElement(RunStages, { run }));
  expect(html).toContain('session GET · connection reset');
  expect(html).toContain('Downloaded');
  expect(html).not.toMatch(/Extraction|Indexing/);
});
