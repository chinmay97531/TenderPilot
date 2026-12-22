import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { PreparationWorkspace } from './workspace';

const tender = '243e9398-74d2-4f12-8951-668ee8dd3eb9';
const workspace = '67588b71-14d2-4049-a6f7-aa7ec2d137c1';
const version = '337f86cd-b5c0-4282-9a05-6b33d3a3188c';
const at = '2026-12-05T10:00:00Z';
const deadline = '2027-01-05T09:00:00Z';
const citation = {
  title: 'Synthetic notice',
  url: '/development/tenders/' + tender + '/documents/' + tender + '/' + version + '?page=2',
  quote: 'Bidders must provide the audited statement.',
  page: 2,
};
const task = {
  id: 'rule-turnover',
  requirement_id: 'turnover',
  revision: 1,
  title: 'Annual turnover',
  description: 'Verified minimum turnover',
  category: 'financial',
  classification: 'mandatory',
  next_action: 'Prepare audited evidence.',
  citations: [citation],
  exemption: null,
  document_ids: ['evidence'],
  dependencies: [],
  deadline,
  state: 'not_started',
  notes: '',
  change: 'added',
  material: 'basis',
  status: 'not_started',
  blockers: [],
};
const document = {
  id: 'evidence',
  title: 'Audited financial statement',
  task_ids: [task.id],
  availability: 'unknown',
  status: 'not_started',
  status_label: 'not_started',
  self_checked: false,
  expiry: null,
  notes: '',
  spec: { financial_year: 2024, expiry_required: false },
};
const view = {
  id: workspace,
  version: 1,
  revision: 1,
  assessment_id: version,
  created_at: at,
  updated_at: at,
  evaluated_at: at,
  current_deadline: deadline,
  archived_at: null,
  stale: false,
  plan: {
    title: 'Synthetic equipment tender',
    reference: 'SYN-1',
    profile_name: 'Fixture business',
    profile_structure: 'individual',
    first_time_bidder: true,
    assessment_status: 'potentially_eligible',
    assessed_at: at,
    coverage_complete: true,
    conflicts: 0,
    deadline,
    documents: [document],
    milestones: [],
    source_versions: [version],
  },
  tasks: [task],
  finance: {
    obligations: [],
    upfront_expenses_inr: '0',
    upfront_refundable_inr: '0',
    conditional: 0,
    unknown: 0,
    working_capital_inr: null,
  },
  readiness: { status: 'preparation_not_started', mandatory: 1, completed: 0, blockers: [] },
};
const empty = {
  has_profile: true,
  deadline_passed: false,
  can_start: true,
  active: null,
  archived: [],
};

afterEach(() => vi.unstubAllGlobals());

it('starts preparation and saves an owned task by stable ID and optimistic version', async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json(empty))
    .mockResolvedValueOnce(Response.json(view, { status: 201 }))
    .mockResolvedValueOnce(
      Response.json({
        ...view,
        version: 2,
        tasks: [
          {
            ...task,
            state: 'prepared',
            status: 'needs_verification',
            blockers: ['Availability is unconfirmed for Audited financial statement.'],
          },
        ],
        readiness: { ...view.readiness, status: 'verification_required' },
      }),
    );
  vi.stubGlobal('fetch', fetch);
  const user = userEvent.setup();
  render(<PreparationWorkspace tender={tender} />);
  await user.click(await screen.findByRole('button', { name: 'Prepare bid' }));
  const item = await screen.findByRole('listitem', { name: 'Annual turnover' });
  expect(within(item).getByRole('link', { name: 'Synthetic notice · Page 2' })).toHaveAttribute(
    'href',
    citation.url,
  );
  await user.selectOptions(within(item).getByRole('combobox'), 'prepared');
  await user.click(within(item).getByRole('button', { name: 'Save task' }));
  expect(await screen.findByRole('heading', { name: 'Verification required' })).toBeVisible();
  expect(
    screen.getByText('Availability is unconfirmed for Audited financial statement.'),
  ).toBeVisible();
  const [[url, request]] = fetch.mock.calls.slice(-1);
  expect(url).toContain('/preparation/' + workspace);
  expect(request.method).toBe('PATCH');
  expect(JSON.parse(request.body)).toMatchObject({
    operation: 'task',
    version: 1,
    task_id: 'rule-turnover',
    status: 'prepared',
  });
});

it('reconciles stale preparation and leaves the authorized report available', async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({
        ...empty,
        active: {
          ...view,
          stale: true,
          readiness: { ...view.readiness, status: 'eligibility_reassessment_required' },
        },
      }),
    )
    .mockResolvedValueOnce(
      Response.json({
        ...view,
        version: 2,
        revision: 2,
        tasks: [{ ...task, change: 'modified' }],
      }),
    );
  vi.stubGlobal('fetch', fetch);
  const user = userEvent.setup();
  render(<PreparationWorkspace tender={tender} />);
  expect(await screen.findByText(/This workspace is stale/)).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Reconcile checklist' }));
  expect(await screen.findByText('Checklist reconciled.')).toBeVisible();
  expect(screen.getByRole('link', { name: 'Download preparation report' })).toHaveAttribute(
    'href',
    '/development/tenders/' + tender + '/assistant/data/preparation/' + workspace + '/report',
  );
  expect(screen.getByText(/financial · not started · modified/)).toBeVisible();
});

it('renders a printable read-only report', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(view)));
  render(<PreparationWorkspace tender={tender} reportId={workspace} />);
  expect(await screen.findByRole('button', { name: 'Print or save as PDF' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Checklist and cited evidence' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Save task' })).not.toBeInTheDocument();
});

it('compares prior clauses, document versions and changed deadlines without editing notes', async () => {
  const previous = {
    version: 1,
    plan: {
      ...view.plan,
      deadline: '2026-12-31T09:00:00Z',
      obligations: [],
      tasks: [
        {
          ...task,
          material: 'old',
          description: 'INR 20 lakh',
          eligibility_status: 'satisfied',
          notes: 'Saved note',
          citations: [{ ...citation, quote: 'Prior minimum INR 20 lakh.' }],
        },
      ],
    },
  };
  const current = {
    ...view,
    version: 2,
    revision: 2,
    tasks: [
      {
        ...task,
        revision: 2,
        material: 'new',
        description: 'INR 30 lakh',
        eligibility_status: 'not_satisfied',
      },
    ],
  };
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ ...empty, active: current }))
    .mockResolvedValueOnce(Response.json([{ version: 1, captured_at: at }]))
    .mockResolvedValueOnce(Response.json(previous));
  vi.stubGlobal('fetch', fetch);
  const user = userEvent.setup();
  render(<PreparationWorkspace tender={tender} catalog />);
  await user.click(await screen.findByRole('button', { name: 'Load reconciliation history' }));
  await user.click(await screen.findByRole('button', { name: /Workspace version 1/ }));
  const diff = await screen.findByRole('region', { name: 'Revision comparison' });
  expect(diff).toHaveTextContent('INR 20 lakh');
  expect(diff).toHaveTextContent('INR 30 lakh');
  expect(diff).toHaveTextContent('satisfied → not satisfied');
  expect(diff).toHaveTextContent('Submission deadline');
  expect(within(diff).getByText('Extended')).toBeVisible();
  await user.click(within(diff).getByText('Previous · Review 1'));
  expect(within(diff).getByText(/Prior minimum/)).toBeVisible();
  expect(screen.getByText(/Saved note/)).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(3);
});
