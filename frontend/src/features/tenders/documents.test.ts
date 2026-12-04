import { expect, it } from 'vitest';
import { canOpen, extractedPages, pageNumber, version } from './documents';

const payload = {
  id: '346b7002-4332-4780-913f-178b0d991049',
  version_number: 1,
  original_filename: 'fixture.pdf',
  status: 'completed',
  size_bytes: 1120,
  page_count: 2,
  created_at: '2026-12-04T12:30:00Z',
  finished_at: '2026-12-04T12:30:10Z',
  available_at: '2026-12-04T12:30:00Z',
  attempts: 1,
  max_attempts: 3,
  error_code: null,
  extractor: 'pdfplumber-v1',
};

it('only advertises PDF delivery for versions accepted by the worker', () => {
  expect(canOpen(version.parse(payload))).toBe(true);
  expect(canOpen(version.parse({ ...payload, status: 'failed' }))).toBe(false);
  expect(canOpen(version.parse({ ...payload, status: 'queued' }))).toBe(false);
});

it('keeps page navigation bounded and validates table cell types', () => {
  expect(pageNumber('0')).toBe(1);
  expect(pageNumber('9999')).toBe(5000);
  expect(pageNumber(['2', '3'])).toBe(1);
  expect(
    extractedPages.parse({
      page: 1,
      page_size: 1,
      total: 1,
      items: [
        {
          page_number: 1,
          original_text: 'नमस्ते ₹',
          normalized_text: 'नमस्ते ₹',
          method: 'native',
          warnings: [],
          tables: [{ method: 'pdfplumber_lines', rows: [['₹', null]], warnings: [] }],
        },
      ],
    }).items[0].tables[0].rows,
  ).toEqual([['₹', null]]);
});
