import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { WorkspaceHome, type DashboardData } from './workspace-home';

const profile = {
  version: 1,
  data: { completed: false },
  complete_sections: [],
  available_sections: 7,
  average_turnover_inr: null,
} as unknown as DashboardData['profile'];

function data(overrides: Partial<DashboardData> = {}): DashboardData {
  return {
    profile,
    saved: [],
    upcoming: [],
    recommendations: [],
    assessments: [],
    preparations: [],
    searches: [],
    notices: [],
    unread: 0,
    ...overrides,
  };
}

it('explains an empty workspace', () => {
  render(<WorkspaceHome data={data()} />);
  expect(screen.getByText('No public tenders saved.')).toBeVisible();
  expect(screen.getByText(/Add categories, locations, or capabilities/)).toBeVisible();
  expect(screen.getByText(/No alerts yet/)).toBeVisible();
  expect(screen.getByText('0 unread')).toBeVisible();
});

it('shows recommendation reasons and saved tender status', () => {
  render(
    <WorkspaceHome
      data={data({
        unread: 1,
        notices: [
          {
            id: 'notice',
            type: 'deadline',
            title: 'A saved tender is closing',
            message: 'Synthetic tender closes within 3 days.',
            href: '/tenders/243e9398-74d2-4f12-8951-668ee8dd3eb9',
            created_at: '2026-06-01T00:00:00Z',
            read_at: null,
          },
        ],
        recommendations: [
          {
            tender: {
              id: '243e9398-74d2-4f12-8951-668ee8dd3eb9',
              title: 'Synthetic pump',
              reference_number: 'SYNTH',
              closes_at: '2026-06-04T00:00:00Z',
            },
            kind: 'relevant',
            reasons: ['Matches your business category.', 'Eligibility has not been assessed.'],
            relevance: '0.8000',
          },
        ],
        saved: [
          {
            tender: {
              id: '243e9398-74d2-4f12-8951-668ee8dd3eb9',
              title: 'Synthetic pump',
              reference_number: 'SYNTH',
              closes_at: '2026-06-04T00:00:00Z',
              status: 'active',
            },
            saved_at: '2026-06-01T00:00:00Z',
            eligibility: 'not_assessed',
            preparation: 'none',
            relevance: '0.8000',
          },
        ],
        searches: [{ id: 'search', name: 'Pumps', enabled: true, notify: true }],
      })}
    />,
  );
  expect(screen.getByText('Matches your business category.')).toBeVisible();
  expect(screen.getAllByText('Eligibility has not been assessed.').length).toBeGreaterThan(0);
  expect(screen.queryByText('Eligibility assessment is current.')).not.toBeInTheDocument();
  expect(screen.getByText('No preparation workspace.')).toBeVisible();
  expect(screen.getByText('Pumps')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Review eligibility' })).toHaveAttribute(
    'href',
    '/tenders/243e9398-74d2-4f12-8951-668ee8dd3eb9/eligibility',
  );
});
