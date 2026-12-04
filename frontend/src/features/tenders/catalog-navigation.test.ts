import { expect, it } from 'vitest';
import { catalogHref, catalogLocation } from './catalog-navigation';
import { remainingTime } from './tender-entry';

it('keeps a selected layout out of API filters', () => {
  const { filters, view } = catalogLocation({ view: 'cards', page: '2', q: 'solar' });
  expect(view).toBe('cards');
  expect(filters.toString()).toBe('q=solar&page=2');
  expect(catalogHref(filters, view, { page: '3' })).toBe('/tenders?q=solar&page=3&view=cards');
});

it('resets the page when a filter is removed and preserves unrelated filters', () => {
  const { filters, view } = catalogLocation({
    view: 'other',
    state: 'Delhi',
    q: 'solar',
    page: '2',
  });
  expect(view).toBe('list');
  expect(catalogHref(filters, view, { state: null, page: null })).toBe('/tenders?q=solar');
});

it('uses published deadlines only for open tenders', () => {
  const now = Date.parse('2026-12-03T00:00:00Z');
  expect(remainingTime({ status: 'active', closes_at: '2026-12-03T04:00:00Z' }, now)).toBe(
    '4 hours left',
  );
  expect(remainingTime({ status: 'active', closes_at: null }, now)).toBeNull();
  expect(remainingTime({ status: 'cancelled', closes_at: '2026-12-03T04:00:00Z' }, now)).toBeNull();
});

it('does not advertise a countdown for a GeM reverse auction', () => {
  const tender = {
    source_key: 'gem',
    reference_number: 'GEM/2099/R/66',
    status: 'active' as const,
    closes_at: '2099-12-03T04:00:00Z',
  };
  expect(remainingTime(tender, Date.parse('2099-12-03T00:00:00Z'))).toBeNull();
});
