import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { LocalEligibility } from './local-eligibility';

const tender = '9ae2e4d1-7a6d-4f34-8f6f-e93ffc039494';
const version = '2340918c-ad27-4a42-b0bb-84352db94ee8';
const source = {
  url: '/development/tenders/' + tender + '/documents/' + tender + '/' + version + '?page=2',
  title: 'Synthetic notice',
  page: 2,
  quote: 'Minimum annual turnover of INR 55 lakh.',
};
const coverage = {
  identified: 1,
  verified: 1,
  pending: 0,
  rejected: 0,
  complete: true,
  conflicts: 0,
};
const result = {
  id: version,
  created_at: '2030-01-01T00:00:00Z',
  stale: true,
  snapshot: {
    coverage,
    first_time_bidder: true,
    result: {
      overall: 'requirements_not_met',
      explanation: 'The declared turnover is below the threshold.',
      findings: [
        {
          id: 'turnover',
          title: 'Annual turnover',
          status: 'not_satisfied',
          required: '55 lakh',
          declared: '5000000',
          next_action: 'Review the turnover floor.',
          classification: 'mandatory',
          explanation: 'The threshold is not met.',
          exemption: null,
          evidence: [source],
        },
      ],
    },
  },
};
afterEach(() => vi.unstubAllGlobals());

it('shows owned profile, outdated assessment, citation and status filter', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        open: true,
        profile: {
          name: 'Fixture business',
          structure: 'individual',
          version: 2,
          completed_sections: 2,
          available_sections: 7,
        },
        review: { stale: false, stage: 'reviewed', coverage, contents: { items: [] } },
        assessment: result,
      }),
    ),
  );
  render(<LocalEligibility tender={tender} />);
  expect(await screen.findByText(/This assessment is outdated/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'Synthetic notice · Page 2' })).toHaveAttribute(
    'href',
    source.url,
  );
  const user = userEvent.setup();
  await user.selectOptions(
    screen.getByRole('combobox', { name: 'Filter requirements by status' }),
    'not_satisfied',
  );
  expect(screen.getByRole('table')).toHaveTextContent('Annual turnover');
  expect(screen.getByRole('button', { name: 'Recalculate assessment' })).toBeEnabled();
});

it('keeps an evidence-only draft from enabling assessment', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        open: true,
        profile: null,
        assessment: null,
        review: {
          stale: false,
          stage: 'extracted',
          coverage: { ...coverage, verified: 0, pending: 1, complete: false },
          contents: {
            items: [
              {
                id: 'turnover',
                title: 'Turnover evidence',
                state: 'pending',
                sources: [
                  {
                    url: source.url,
                    document_name: source.title,
                    page_start: source.page,
                    passage: source.quote,
                  },
                ],
              },
            ],
          },
        },
      }),
    ),
  );
  render(<LocalEligibility tender={tender} />);
  expect(await screen.findByText('Cited candidates are awaiting operator review.')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Set up your business profile' })).toBeVisible();
  await userEvent.click(screen.getByText('Requirements awaiting review'));
  expect(screen.getByRole('link', { name: 'Synthetic notice · Page 2' })).toHaveAttribute(
    'href',
    source.url,
  );
  expect(screen.queryByRole('button', { name: 'Run assessment' })).not.toBeInTheDocument();
});
