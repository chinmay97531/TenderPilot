import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AnalysisPanel } from './analysis-panel';

const id = 'e5afaa67-dcbb-47f1-bc54-313d4b45db25';
const document = 'e5afaa67-dcbb-47f1-bc54-313d4b45db26';
const version = 'e5afaa67-dcbb-47f1-bc54-313d4b45db27';
const citation = {
  tender_id: id,
  document_id: document,
  version_id: version,
  version_number: 1,
  page: 2,
  table: null,
  section: null,
  quote: 'The bidder must provide INR 5 lakh.',
};
const finding = {
  category: 'financial',
  key: 'emd',
  statement: citation.quote,
  value: 'INR 5 lakh',
  condition: null,
  entity: null,
  unit: null,
  period: null,
  item: null,
  supporting_document: null,
  classification: 'mandatory',
  exemption: null,
  amount_inr: '500000',
  percentage: null,
  calendar_date: null,
  status: 'found',
  listing_value: null,
  severity: null,
  citations: [citation],
};
const analysis = {
  id,
  status: 'partial',
  provider: 'mock',
  model: 'fixture',
  created_at: '2030-01-02T00:00:00Z',
  finished_at: null,
  error_code: null,
  source_versions: [version],
  input_tokens: 10,
  output_tokens: 5,
  cached_tokens: 0,
  requests: 1,
  estimated_cost: null,
  duration_seconds: null,
  reuse_count: 0,
  result: {
    short_summary: citation.quote,
    summary_citations: [citation],
    findings: [
      finding,
      { ...finding, category: 'eligibility', key: 'experience' },
      { ...finding, category: 'documents', key: 'gst' },
    ],
    coverage: {},
    roadmap: [],
    complexity: 'Review requirements',
    warnings: ['Some pages were omitted.'],
    pages_included: 1,
    pages_available: 2,
    pages_omitted: ['2'],
    invalid_findings: 0,
  },
};

function show() {
  const query = new QueryClient();
  return render(
    <QueryClientProvider client={query}>
      <AnalysisPanel tender={id} />
    </QueryClientProvider>,
  );
}
afterEach(() => vi.unstubAllGlobals());

it('displays analysis sections, source links, and partial disclosure', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        status: 'partial',
        reason: null,
        current: analysis,
        history: [],
        has_more: false,
      }),
    ),
  );
  show();
  expect(await screen.findByRole('heading', { name: 'Tender summary' })).toBeInTheDocument();
  expect(screen.getByText('Some pages were omitted.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Financial requirements' }));
  expect(screen.getByRole('heading', { name: 'emd' })).toBeInTheDocument();
  const disclosure = screen.getByText('Evidence · version 1, page 2');
  fireEvent.click(disclosure);
  expect(screen.getByText('Open source page 2')).toHaveAttribute(
    'href',
    '/development/tenders/' + id + '/documents/' + document + '/' + version + '?page=2',
  );
  fireEvent.click(screen.getByRole('button', { name: 'Eligibility' }));
  expect(screen.getByRole('heading', { name: 'experience' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Required documents' }));
  expect(screen.getByRole('heading', { name: 'gst' })).toBeInTheDocument();
});

it('displays a load error for an unauthorized response', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 401 })));
  show();
  expect(await screen.findByText('Access required.')).toBeInTheDocument();
});

it('disables generation while the request is in progress', async () => {
  const fetcher = vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return new Promise(() => {});
    return Promise.resolve(
      Response.json({
        status: 'not_requested',
        reason: null,
        current: null,
        history: [],
        has_more: false,
      }),
    );
  });
  vi.stubGlobal('fetch', fetcher);
  show();
  const button = await screen.findByRole('button', { name: 'Request analysis' });
  fireEvent.click(button);
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Analysis in progress' })).toBeDisabled(),
  );
  expect(fetcher.mock.calls.filter((call) => call[1]?.method === 'POST')).toHaveLength(1);
});

it('labels an older run as stale', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        status: 'stale',
        reason: null,
        current: { ...analysis, status: 'stale' },
        history: [],
        has_more: false,
      }),
    ),
  );
  show();
  expect(
    await screen.findByText('This analysis refers to earlier source material or settings.'),
  ).toBeInTheDocument();
});
