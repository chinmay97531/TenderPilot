import { render, screen } from '@testing-library/react';
import { it, expect } from 'vitest';
import { overview } from '@/features/tenders/catalog';
import { Health } from './health';

const row = {
  source: 'gem',
  active: 3,
  total: 8,
  stale: true,
  status: 'failed',
  repeated_failures: true,
  oldest_observation: null,
  latest_observation: null,
  last_attempt: '2026-12-22T10:00:00Z',
  last_success: '2026-12-07T22:53:00Z',
  last_document_processed: null,
};
const data = {
  total: 8,
  bids: 8,
  reverse_auctions: 0,
  boq: 0,
  custom: 0,
  upcoming_deadlines: 3,
  sources: [{ label: 'GeM', count: 8 }],
  ministries: [],
  departments: [],
  categories: [],
  recent: [],
};
it('shows delayed data, document coverage and the successful job in IST independently of the latest failure', () => {
  render(
    <Health data={overview.parse({ ...data, freshness: [{ ...row, documented_notices: 2 }] })} />,
  );
  expect(screen.getByText(/Delayed · Repeated failures/)).toBeVisible();
  expect(screen.getByRole('link', { name: /Last successful sync/ })).toHaveTextContent(
    /8 Dec 2026.*4:23 am IST/,
  );
  expect(screen.getByRole('link', { name: /With documents/ })).toHaveTextContent('2');
  expect(screen.getByRole('link', { name: /Active notices/ })).toHaveAttribute(
    'href',
    '/tenders?status=active',
  );
});
it('never presents incomplete coverage or missing counts as zero', () => {
  const view = render(<Health data={overview.parse({ ...data, freshness: [row] })} />);
  expect(screen.getByRole('link', { name: /With documents/ })).toHaveTextContent('—');
  view.rerender(<Health data={overview.parse({ ...data, total: 9, freshness: [row] })} />);
  expect(screen.getByRole('link', { name: /Active notices/ })).toHaveTextContent('—');
  view.rerender(<Health />);
  expect(screen.getByRole('status')).toHaveTextContent(/unavailable/);
});
