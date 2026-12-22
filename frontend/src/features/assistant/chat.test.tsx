import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { AnswerView, TenderChat } from './chat';
import { streamAnswer } from './client';

const tender = 'a3b0324f-7562-45dd-be84-2e288a1f44f1';
const document = 'a388308e-57b5-4324-be38-e6ccec3e81ed';
const version = 'c6a68a26-1e4c-4bdb-9e84-074a8aff4ff9';
const answer = {
  answer: 'These cited clauses address the question.',
  status: 'answered' as const,
  findings: [],
  requirements: [],
  financial: [{ text: 'A bid security deposit of INR 1200 is required.', source: 'C1' }],
  deadlines: [],
  citations: [
    {
      id: 'C1',
      document_id: document,
      version_id: version,
      document_name: 'Synthetic notice',
      document_type: 'bid',
      page_start: 2,
      page_end: 2,
    },
  ],
  missing: [],
  conflicts: [],
  next_actions: [],
  follow_up: [],
};

afterEach(() => vi.unstubAllGlobals());

it('renders Markdown text without attaching external links or images', () => {
  render(
    <AnswerView
      tender={tender}
      answer={{
        ...answer,
        citations: [],
        answer:
          '### Bid terms\n\n**Security deposit**\n\n| Term | Amount |\n| --- | --- |\n| EMD | 1200 |\n\n[External page](https://example.test)\n\n![Remote image](https://example.test/image.png)\n\n<script>unsafe()</script>',
      }}
    />,
  );
  expect(screen.getByText('Security deposit').tagName).toBe('STRONG');
  expect(screen.getByRole('heading', { name: 'Bid terms' })).toBeVisible();
  expect(screen.getByRole('columnheader', { name: 'Amount' })).toBeVisible();
  expect(screen.getByRole('cell', { name: '1200' })).toBeVisible();
  expect(screen.getByText('External page')).toBeVisible();
  expect(screen.queryByRole('link')).not.toBeInTheDocument();
  expect(screen.queryByRole('img')).not.toBeInTheDocument();
  expect(screen.queryByText('unsafe()')).not.toBeInTheDocument();
});

it('reports when the assistant is disabled', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 404 })));
  render(<TenderChat tender={tender} />);
  expect(
    await screen.findByText('The tender assistant is disabled or unavailable here.'),
  ).toBeVisible();
});

it.each([
  [404, 'disabled', 'The tender assistant is disabled in this environment.'],
  [
    503,
    'provider_not_configured',
    'The tender assistant is enabled, but its AI provider setup is incomplete.',
  ],
])('displays the assistant status reason for HTTP %s', async (status, reason, expected) => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      new Response(null, {
        status,
        headers: { 'X-TenderPilot-Assistant-State': reason },
      }),
    ),
  );
  render(<TenderChat tender={tender} />);
  expect(await screen.findByText(expected)).toBeVisible();
});

it('displays indexing readiness from the API', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({ enabled: true, mode: 'mock', documents_ready: false }))
      .mockResolvedValueOnce(Response.json([])),
  );
  render(<TenderChat tender={tender} />);
  expect(await screen.findByText('Documents are not ready for search')).toBeVisible();
});

it('streams validated citations and loads persisted chat history', async () => {
  const encoder = new TextEncoder();
  let writer: ReadableStreamDefaultController<Uint8Array>;
  let completed = false;
  const history = { id: tender, question: 'How much EMD?', status: 'completed', answer };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/status'))
        return Response.json({ enabled: true, mode: 'mock', documents_ready: true });
      if (url.endsWith('/conversations'))
        return Response.json(
          init?.method === 'POST' ? { id: tender, title: 'Tender conversation' } : [],
        );
      if (init?.method === 'POST') {
        return new Response(
          new ReadableStream<Uint8Array>({
            start(controller) {
              writer = controller;
              writer.enqueue(encoder.encode('event: progress\ndata: {}\n\n'));
            },
          }),
          { headers: { 'Content-Type': 'text/event-stream' } },
        );
      }
      return Response.json(completed ? [history] : []);
    }),
  );
  render(<TenderChat tender={tender} />);
  const user = userEvent.setup();
  const input = await screen.findByRole('textbox', { name: 'Ask about this tender' });
  await user.type(input, 'How much EMD?');
  await user.click(screen.getByRole('button', { name: 'Send question' }));
  expect(await screen.findByText('Reviewing tender evidence…')).toBeVisible();
  completed = true;
  writer!.enqueue(encoder.encode('event: answer\ndata: ' + JSON.stringify({ answer }) + '\n\n'));
  writer!.close();
  const citation = await screen.findByRole('link', { name: /synthetic notice/i });
  expect(citation).toHaveAttribute(
    'href',
    '/development/tenders/' + tender + '/documents/' + document + '/' + version + '?page=2',
  );
  expect(screen.getByText('How much EMD?')).toBeVisible();
});

it('rejects structured stream failures without displaying raw error data', async () => {
  const response = new Response('event: failure\ndata: {"code":"timeout"}\n\n', {
    headers: { 'Content-Type': 'text/event-stream' },
  });
  await expect(streamAnswer(response, vi.fn())).rejects.toThrow('The assistant could not complete');
});

it('distinguishes an exhausted provider quota from an application request limit', async () => {
  const response = new Response('event: failure\ndata: {"code":"provider_rate_limited"}\n\n', {
    headers: { 'Content-Type': 'text/event-stream' },
  });
  await expect(streamAnswer(response, vi.fn())).rejects.toThrow('AI provider quota');
});

it('searches a published version, keeps real page numbers and restores the cited text', async () => {
  const { PublishedPage } = await import('./published-page');
  const path = 'assistant/sources/' + tender + '/' + document + '/' + version;
  const fetch = vi.fn(async (url: string) => {
    const search = url.includes('&q=');
    return Response.json({
      total: search ? 1 : 4,
      download_available: false,
      items: [
        {
          page_number: search ? 4 : 2,
          method: 'native',
          normalized_text: search ? 'Clause 4 (GST)' : 'INR 1200 deposit',
        },
      ],
    });
  });
  vi.stubGlobal('fetch', fetch);
  render(<PublishedPage path={path} page={2} passage="INR 1200" />);
  const user = userEvent.setup();
  expect((await screen.findByText('INR 1200')).tagName).toBe('MARK');
  await user.type(screen.getByRole('searchbox'), '(GST)');
  await user.click(screen.getByText('Find'));
  expect(await screen.findByText('Page 4 · Match 1 of 1')).toBeVisible();
  expect(screen.getByText('(GST)').tagName).toBe('MARK');
  expect(screen.getByRole('button', { name: 'Next match' })).toBeDisabled();
  expect(fetch.mock.calls[1][0]).toBe('/api/workspace/' + path + '?page=1&q=(GST)');
  await user.click(screen.getByText('Return to page 2'));
  expect(await screen.findByText('Page 2 of 4')).toBeVisible();
});

it('requires an explicit PDF preview and rejects untrusted destinations', async () => {
  const { PublishedPage } = await import('./published-page');
  const path = 'assistant/sources/' + tender + '/' + document + '/' + version;
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({
        total: 2,
        download_available: true,
        items: [{ page_number: 2, method: 'native', normalized_text: 'Clause 2' }],
      }),
    )
    .mockResolvedValueOnce(Response.json({ url: 'https://example.test/source.pdf' }))
    .mockResolvedValueOnce(
      Response.json({
        url: 'https://example.s3.us-east-2.amazonaws.com/file.pdf?response-content-disposition=inline%3B',
      }),
    );
  vi.stubGlobal('fetch', fetch);
  render(<PublishedPage path={path} page={2} passage="Missing phrase" />);
  const user = userEvent.setup();
  expect(await screen.findByText(/Exact highlight unavailable/)).toBeVisible();
  expect(fetch).toHaveBeenCalledTimes(1);
  await user.click(screen.getByText('View PDF'));
  expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable');
  expect(screen.queryByTitle('Original tender PDF')).toBeNull();
  await user.click(screen.getByText('View PDF'));
  const frame = await screen.findByTitle('Original tender PDF');
  expect(frame).toHaveAttribute('referrerPolicy', 'no-referrer');
  expect(frame.getAttribute('src')).toMatch(/#page=2$/);
});
