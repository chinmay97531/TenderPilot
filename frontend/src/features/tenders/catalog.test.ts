import { expect, it } from 'vitest';
import { catalogParams, closingDate, money } from '@/features/tenders/catalog';

it('keeps supported URL filters and omits blanks and unknown values', () => {
  expect(
    catalogParams({
      q: ' maintenance ',
      organization: 'Power & Water',
      status: 'active',
      page: ['2', '3'],
      state: ' ',
      internal: 'private',
    }).toString(),
  ).toBe('q=maintenance&organization=Power+%26+Water&status=active&page=2');
});

it('displays missing amounts and deadlines separately from zero and real deadlines', () => {
  expect(money(null)).toBe('Unavailable');
  expect(money('0.00')).toBe('₹0');
  expect(closingDate(null)).toBe('Unavailable');
  expect(closingDate('2099-12-30T19:00:00Z')).toMatch(/31 Dec 2099.*IST/);
});
