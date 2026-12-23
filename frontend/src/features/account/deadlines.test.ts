import { describe, it, expect } from 'vitest';
import { istDay, urgency } from './deadlines';
import { safeReturn, protectedPath } from './routes';
const now = Date.parse('2026-12-23T18:00:00Z');
const notice = {
  id: '1',
  title: 'Pump',
  status: 'active',
  reference_number: 'B',
  closes_at: '2026-12-23T18:15:00Z',
};
describe('Personal deadline calendar', () => {
  it('changes date at midnight in India', () => {
    expect(istDay(now)).toBe('2026-12-23');
    expect(istDay(now + 1800000)).toBe('2026-12-24');
    expect(urgency(notice, now)).toBe(0);
  });
  it.each([
    [0, -1],
    [1, 1],
    [24, 1],
    [25, 2],
    [72, 2],
    [73, 3],
    [168, 3],
    [169, 4],
  ])('places a notice closing in %i hours in bucket %i', (hours, expected) =>
    expect(
      urgency({ ...notice, closes_at: new Date(now + hours * 3600000).toISOString() }, now),
    ).toBe(expected),
  );
  it.each([
    { status: 'cancelled' },
    { status: 'expired' },
    { closes_at: null },
    { closes_at: 'unknown' },
    { tender_type: 'reverse_auction' },
    { source_key: 'gem', reference_number: 'GEM/2026/R/123' },
  ])('excludes non-biddable dates %o', (partial) =>
    expect(urgency({ ...notice, ...partial }, now)).toBe(-1),
  );
});
it.each(['recommendations', 'deadlines', 'eligibility', 'bid-preparation', 'saved-tenders'])(
  'protects %s and allows sign-in return',
  (name) => {
    const path = '/account/' + name;
    expect(protectedPath(path)).toBe(true);
    expect(safeReturn(path)).toBe(path);
    expect(protectedPath(path + '/other')).toBe(false);
  },
);
