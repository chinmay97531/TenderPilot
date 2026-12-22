import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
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

afterEach(() => vi.unstubAllGlobals());

it('removes a saved tender and its deadline after the account API accepts the change', async () => {
  const tender = {
    id: '243e9398-74d2-4f12-8951-668ee8dd3eb9',
    reference_number: 'SYNTH',
    title: 'Synthetic pump',
    closes_at: '2027-02-04T00:00:00Z',
    status: 'active',
  };
  const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal('fetch', fetch);
  const { container } = render(
    <WorkspaceHome
      data={data({
        saved: [
          {
            tender,
            saved_at: '2026-12-05T00:00:00Z',
            eligibility: 'not_assessed',
            preparation: 'none',
            relevance: null,
          },
        ],
        upcoming: [tender],
      })}
    />,
  );
  const saved = within(container.querySelector('#saved-tenders') as HTMLElement);
  const upcoming = within(container.querySelector('#deadlines') as HTMLElement);
  expect(upcoming.getByRole('link', { name: tender.title })).toBeVisible();
  await userEvent.click(saved.getByRole('button', { name: 'Remove saved tender' }));
  expect(await saved.findByText('No public tenders saved.')).toBeVisible();
  expect(upcoming.queryByRole('link', { name: tender.title })).not.toBeInTheDocument();
  expect(fetch).toHaveBeenCalledWith('/api/workspace/saved-tenders/' + tender.id, {
    method: 'DELETE',
    cache: 'no-store',
  });
});

it('limits waiver filters to explicit reviewed signals in this shortlist', async () => {
  const base = { kind: 'relevant', reasons: [], relevance: '0.7500' };
  render(
    <WorkspaceHome
      data={data({
        recommendations: [
          {
            ...base,
            tender: { id: 'one', title: 'Reviewed pump', reference_number: 'R1', closes_at: null },
            review_signals: ['emd_exemption'],
            documents: ['Udyam proof'],
          },
          {
            ...base,
            tender: { id: 'two', title: 'Unknown pump', reference_number: 'R2', closes_at: null },
          },
        ],
      })}
    />,
  );
  const user = userEvent.setup();
  expect(screen.queryByRole('option', { name: 'Experience exemption documented' })).toBeNull();
  await user.selectOptions(
    screen.getByRole('combobox', { name: 'Filter this shortlist' }),
    'emd_exemption',
  );
  expect(screen.queryByText('Unknown pump')).toBeNull();
  await user.click(screen.getByText('Documents to check'));
  expect(screen.getByText('Udyam proof')).toBeVisible();
});

it('surfaces recent corrigenda with only internal tender links', () => {
  const notice = {
    id: '1',
    type: 'corrigendum',
    title: 'Updated notice',
    message: 'New deadline',
    href: '/tenders/243e9398-74d2-4f12-8951-668ee8dd3eb9',
    created_at: '2026-06-01T00:00:00Z',
    read_at: null,
  };
  render(
    <WorkspaceHome
      data={data({
        notices: [
          notice,
          { ...notice, id: '2', href: 'https://example.test', message: 'Other update' },
        ],
      })}
    />,
  );
  expect(screen.getByRole('link', { name: 'Review amendment' })).toHaveAttribute(
    'href',
    notice.href + '#corrigenda',
  );
  expect(screen.getByRole('link', { name: /Recent amendments 2/ })).toHaveAttribute(
    'href',
    '#amendments',
  );
  expect(screen.getByText('Other update')).toBeVisible();
});

it('can watch a buyer organization without a keyword', async () => {
  const { SavedSearches } = await import('./alerts-center');
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json({}))
    .mockResolvedValueOnce(Response.json([{ id: 'one', name: 'Pump buyer', enabled: true }]));
  vi.stubGlobal('fetch', fetch);
  render(<SavedSearches />);
  const user = userEvent.setup();
  await user.type(screen.getByRole('textbox', { name: 'Name' }), 'Pump buyer');
  await user.type(screen.getByRole('textbox', { name: 'Buyer organization' }), 'Water board');
  await user.click(screen.getByRole('button', { name: 'Save search' }));
  expect(await screen.findByText('Pump buyer')).toBeVisible();
  expect(JSON.parse(fetch.mock.calls[1][1].body).filters).toMatchObject({
    q: null,
    organization: 'Water board',
  });
});
