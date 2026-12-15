import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { accountRequest } from '@/features/account/client';
import { IngestionAdmin } from './ingestion-admin';
import { MarketPanel } from './market-panel';

vi.mock('@/features/account/client', () => ({ accountRequest: vi.fn() }));
const date = '2026-12-14T01:00:00Z';

it('distinguishes a public sync from an overdue source attempt', async () => {
  const pulse = {
    metrics: [],
    total: 3,
    breakdown: 'Categories',
    categories: [],
    items: [],
    freshness: undefined,
  };
  const view = render(<MarketPanel pulse={pulse} />);
  expect(screen.queryByText(/Last public row/)).toBeNull();
  view.rerender(
    <MarketPanel
      pulse={{
        ...pulse,
        freshness: [
          {
            source: 'gem',
            total: 3,
            active: 2,
            oldest_observation: date,
            latest_observation: date,
            latest_public_sync: date,
            status: 'running',
            last_attempt: date,
            attempt_overdue: true,
            last_success: null,
            last_document_processed: null,
            stale: true,
          },
        ],
      }}
    />,
  );
  await userEvent.click(screen.getByText(/Check for updates/));
  expect(screen.getByText(/Last public row sync/)).toBeVisible();
  expect(screen.getByText(/Running for over an hour/)).toBeVisible();
});

it('shows partial listing outcomes to administrators', async () => {
  vi.mocked(accountRequest).mockResolvedValue({ role: 'admin' });
  const request = vi.fn().mockResolvedValue(
    Response.json({
      listing_history: [
        {
          created_at: date,
          finished_at: date,
          status: 'succeeded',
          records_seen: 7,
          records_failed: 1,
        },
      ],
    }),
  );
  vi.stubGlobal('fetch', request);
  render(<IngestionAdmin />);
  await userEvent.click(await screen.findByText('Recent GeM listing jobs'));
  expect(request).toHaveBeenCalledWith('/api/admin/ingestion/status', {
    method: 'GET',
    cache: 'no-store',
  });
  expect(screen.getByText(/partial · 7 seen · 1 failed/)).toBeVisible();
});

it('does not request listing diagnostics for ordinary accounts', async () => {
  vi.mocked(accountRequest).mockResolvedValue({ role: 'user' });
  const request = vi.fn();
  vi.stubGlobal('fetch', request);
  render(<IngestionAdmin />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Administrator access is required');
  expect(request).not.toHaveBeenCalled();
});
