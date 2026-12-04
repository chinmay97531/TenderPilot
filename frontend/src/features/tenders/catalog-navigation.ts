import { catalogParams } from './catalog';

export type CatalogView = 'list' | 'cards';

export function catalogLocation(raw: Parameters<typeof catalogParams>[0]) {
  const view: CatalogView = raw.view === 'cards' ? 'cards' : 'list';
  return { view, filters: catalogParams(raw) };
}

export function catalogHref(
  filters: URLSearchParams,
  view: string,
  changes: Record<string, string | null> = {},
  base = '/tenders',
) {
  const next = new URLSearchParams(filters);
  for (const [key, value] of Object.entries(changes)) {
    if (value === null) next.delete(key);
    else next.set(key, value);
  }
  if (view === 'cards') next.set('view', 'cards');
  return next.size ? base + '?' + next.toString() : base;
}
