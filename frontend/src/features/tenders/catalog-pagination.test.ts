import { expect, it } from 'vitest';
import {
  CATALOG_MAX_PAGE,
  hasNextPage,
  pageWindow,
  resultRange,
  totalPages,
} from './catalog-pagination';

it('computes total pages with the API page cap', () => {
  expect(totalPages(0, 20)).toBe(1);
  expect(totalPages(20, 20)).toBe(1);
  expect(totalPages(21, 20)).toBe(2);
  expect(totalPages(1_000_000, 20)).toBe(CATALOG_MAX_PAGE);
});

it('computes the visible result range for a page', () => {
  expect(resultRange(1, 20, 45)).toEqual({ start: 1, end: 20 });
  expect(resultRange(2, 20, 45)).toEqual({ start: 21, end: 40 });
  expect(resultRange(3, 20, 45)).toEqual({ start: 41, end: 45 });
  expect(resultRange(1, 20, 0)).toEqual({ start: 0, end: 0 });
});

it('builds a compact page window with ellipses', () => {
  expect(pageWindow(1, 5)).toEqual([1, 2, 3, 4, 5]);
  expect(pageWindow(1, 10)).toEqual([1, 2, 3, '…', 10]);
  expect(pageWindow(5, 10)).toEqual([1, '…', 3, 4, 5, 6, 7, '…', 10]);
  expect(pageWindow(10, 10)).toEqual([1, '…', 8, 9, 10]);
});

it('gates next-page availability with the catalog max page', () => {
  expect(hasNextPage(1, 20, 40)).toBe(true);
  expect(hasNextPage(2, 20, 40)).toBe(false);
  expect(hasNextPage(CATALOG_MAX_PAGE, 20, Number.MAX_SAFE_INTEGER)).toBe(false);
});
