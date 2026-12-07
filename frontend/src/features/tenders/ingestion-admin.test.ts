import { describe, expect, test } from 'vitest';
import {
  guidanceForError,
  MAX_SEQUENTIAL_RUNS,
  shouldStopSequentialRuns,
} from './ingestion-admin';

describe('ingestion admin helpers', () => {
  test('maps known failure codes to operator guidance', () => {
    expect(guidanceForError('daily_request_budget')).toMatch(/UTC day reset/i);
    expect(guidanceForError('unverified_reference')).toMatch(/linked or observed/i);
    expect(guidanceForError('empty_document')).toMatch(/empty or invalid PDF/i);
    expect(guidanceForError('mystery_code')).toMatch(/Inspect acquisition logs/i);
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
