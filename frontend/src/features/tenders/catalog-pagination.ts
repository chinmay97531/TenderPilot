/** API maximum for tender catalog `page` (matches backend TenderFilters). */
export const CATALOG_MAX_PAGE = 5000;

export type PageWindowItem = number | '…';

export function totalPages(total: number, pageSize: number): number {
  if (total <= 0 || pageSize <= 0) return 1;
  return Math.min(CATALOG_MAX_PAGE, Math.max(1, Math.ceil(total / pageSize)));
}

export function resultRange(
  page: number,
  pageSize: number,
  total: number,
): { start: number; end: number } {
  if (total <= 0 || pageSize <= 0) return { start: 0, end: 0 };
  const start = (Math.max(1, page) - 1) * pageSize + 1;
  const end = Math.min(total, Math.max(1, page) * pageSize);
  return { start, end };
}

/** Compact page list with ellipses, e.g. `[1, '…', 4, 5, 6, '…', 40]`. */
export function pageWindow(
  current: number,
  pages: number,
  radius = 2,
): PageWindowItem[] {
  if (pages <= 0) return [1];
  const page = Math.min(Math.max(1, current), pages);
  if (pages <= radius * 2 + 3) {
    return Array.from({ length: pages }, (_, index) => index + 1);
  }

  const items: PageWindowItem[] = [];
  const windowStart = Math.max(2, page - radius);
  const windowEnd = Math.min(pages - 1, page + radius);

  items.push(1);
  if (windowStart > 2) items.push('…');
  for (let value = windowStart; value <= windowEnd; value += 1) items.push(value);
  if (windowEnd < pages - 1) items.push('…');
  items.push(pages);
  return items;
}

export function hasNextPage(page: number, pageSize: number, total: number): boolean {
  return page < CATALOG_MAX_PAGE && page * pageSize < total;
}
