import { expect, it, vi } from 'vitest';
import { readPulse } from './pulse';
import { listTenders, readOverview } from './catalog-api';

vi.mock('./catalog-api', () => ({ listTenders: vi.fn(), readOverview: vi.fn() }));

it('uses seven inclusive IST dates and keeps failed counts distinct from zero', async () => {
  vi.mocked(readOverview).mockRejectedValue(new Error('unavailable'));
  vi.mocked(listTenders).mockImplementation(async (params) => {
    if (params.has('published_from')) throw new Error('unavailable');
    return { items: [], total: 0, page: 1, page_size: 1 };
  });
  const result = await readPulse(new Date('2026-12-31T19:00:00Z'));
  expect(result.metrics.map((m) => m.value)).toEqual([0, undefined, 0]);
  expect(result.metrics[1].query).toBe(
    'published_from=2026-12-26&published_to=2027-01-01&sort=recent',
  );
  expect(result.metrics[2].query).toBe(
    'status=active&closing_from=2027-01-01&closing_to=2027-01-07',
  );
  expect(result.total).toBeUndefined();
});
