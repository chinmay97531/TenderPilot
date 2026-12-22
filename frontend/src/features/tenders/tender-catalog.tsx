import Link from 'next/link';
import { LayoutGrid, List, RotateCcw, Search, X } from 'lucide-react';
import { PageHeading } from '@/components/ui/workspace';
import { buttonClass } from '@/components/ui/button';
import { TenderFilters, fields, selects } from '@/features/tenders/filters';
import { catalogHref, catalogLocation } from '@/features/tenders/catalog-navigation';
import { listDevelopmentTenders, listTenders } from '@/features/tenders/catalog-api';
import { CatalogSearch } from '@/features/tenders/catalog-search';
import { CatalogPagination } from '@/features/tenders/catalog-pager';
import { totalPages } from '@/features/tenders/catalog-pagination';
import { TenderEntry } from '@/features/tenders/tender-entry';
import { apiFailure } from '@/lib/api-client';
import { demoDisabled } from '@/lib/development-auth';

export async function TenderCatalog({
  searchParams,
  development = false,
}: {
  searchParams: PageProps<'/tenders'>['searchParams'];
  development?: boolean;
}) {
  const base = development ? '/development/tenders' : '/tenders';
  const demo = development && !demoDisabled();
  const { filters, view } = catalogLocation(await searchParams);
  const href = (params: URLSearchParams, mode = view, changes = {}) =>
    catalogHref(params, mode, changes, base);
  let result;
  let error;
  try {
    result = await (development ? listDevelopmentTenders : listTenders)(filters);
  } catch (issue) {
    error = apiFailure(issue, 'The tender catalog is temporarily unavailable.');
  }

  const active = [...filters].filter(
    ([key, value]) =>
      key !== 'page' && key !== 'page_size' && (key !== 'sort' || value !== 'closing'),
  );
  const clear = href(new URLSearchParams(), view);
  const removable = (key: string) => href(filters, view, { [key]: null, page: null });

  return (
    <main id="main-content" className="shell space-y-4 pt-6 pb-16">
      <PageHeading
        title={
          demo
            ? 'Synthetic tender catalog'
            : development
              ? 'Development tender catalog'
              : 'Explore tenders'
        }
        description={
          demo
            ? 'Search fictional procurement notices for the judge walkthrough.'
            : development
              ? 'Search stored notices by keyword, reference, or deadline.'
              : undefined
        }
      />
      <CatalogSearch
        filters={filters.toString()}
        view={view}
        base={base}
        key={href(filters, view, { q: null, page: null })}
      />

      <nav className="flex flex-wrap gap-2" aria-label="Quick filters">
        {[
          ['status', 'active', 'Open by deadline'],
          ['status', 'expired', 'Closed'],
          ['msme_exemption', 'true', 'MSME exemption published'],
          ['sort', 'imported', 'Latest imports'],
        ].map(([key, value, label]) => {
          const selected = filters.get(key) === value;
          return (
            <Link
              key={value}
              prefetch={false}
              aria-current={selected ? 'true' : undefined}
              className={
                'inline-flex items-center min-h-10 gap-2 rounded-full border px-4 text-sm ' +
                (selected
                  ? 'border-primary bg-primary/10 text-primary'
                  : 'border-border bg-card/60 hover:border-primary')
              }
              href={href(filters, view, { [key]: selected ? null : value, page: null })}
            >
              {label}
              {selected && <X size={14} aria-hidden />}
            </Link>
          );
        })}
      </nav>
      <div className="catalog-layout grid gap-4 xl:grid-cols-[14.5rem_minmax(0,1fr)]">
        <TenderFilters key={filters.toString()} values={filters} view={view} base={base} />
        <section id="catalog-results" aria-label="Search results" className="min-w-0 space-y-4">
          {active.length > 0 && (
            <div className="flex flex-wrap items-center gap-2" aria-label="Applied filters">
              {active.map(([key, value]) => {
                const select = selects.find((item) => item.name === key);
                const label =
                  select?.label ?? fields.find((item) => item.name === key)?.label ?? 'Search';
                const text = select?.options.find(([option]) => option === value)?.[1] ?? value;
                return (
                  <Link
                    key={key}
                    href={removable(key)}
                    aria-label={`Remove filter ${label}: ${text}`}
                    className="inline-flex min-h-11 max-w-full items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 text-sm hover:text-primary"
                  >
                    <span className="break-all">
                      {label} · {text}
                    </span>
                    <X size={14} className="shrink-0" aria-hidden="true" />
                  </Link>
                );
              })}
              <Link href={clear} className={buttonClass('ghost', 'text-primary')}>
                <RotateCcw size={16} aria-hidden="true" /> Clear all
              </Link>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <p className="text-sm font-medium text-muted-foreground">
                {result
                  ? `${new Intl.NumberFormat('en-IN').format(result.total)} ${result.total === 1 ? 'tender' : 'tenders'}`
                  : 'Catalog results'}
              </p>
              {result && result.total > 0 && (
                <p className="text-xs text-muted-foreground">
                  Page {new Intl.NumberFormat('en-IN').format(result.page)} of{' '}
                  {new Intl.NumberFormat('en-IN').format(
                    totalPages(result.total, result.page_size),
                  )}
                </p>
              )}
            </div>
            <nav
              aria-label="Results view"
              className="flex items-center gap-1 rounded-xl border border-border bg-card p-1"
            >
              {(
                [
                  { mode: 'list', label: 'List', Icon: List },
                  { mode: 'cards', label: 'Cards', Icon: LayoutGrid },
                ] as const
              ).map(({ mode, label, Icon }) => (
                <Link
                  key={mode}
                  href={href(filters, mode)}
                  aria-current={view === mode ? 'true' : undefined}
                  className={buttonClass('ghost', view === mode ? 'bg-muted text-primary' : '')}
                >
                  <Icon size={15} aria-hidden="true" /> {label}
                </Link>
              ))}
            </nav>
          </div>
          {error && (
            <div className="surface p-6">
              <p role="alert" className="text-destructive">
                {error}
              </p>
              <a
                href={href(filters, view)}
                className="mt-2 inline-flex min-h-11 items-center font-medium text-primary hover:underline"
              >
                Reload results
              </a>
            </div>
          )}
          {result &&
            (result.items.length ? (
              <ul
                className={
                  view === 'cards' ? 'catalog-cards grid gap-3' : 'glass divide-y divide-border'
                }
              >
                {result.items.map((item) => (
                  <TenderEntry key={item.id} tender={item} card={view === 'cards'} base={base} />
                ))}
              </ul>
            ) : (
              <div className="glass catalog-empty p-6">
                <Search size={24} className="mb-3 text-primary" aria-hidden="true" />
                <h2 className="text-lg font-semibold">
                  {result.total ? 'No tenders on this page' : 'No tenders found'}
                </h2>
                <p className="mt-1 text-muted-foreground">
                  {active.length
                    ? 'Clear filters or try a different search.'
                    : development
                      ? 'There are no stored tenders.'
                      : 'There are no publicly available tenders in the catalog.'}
                </p>
                {active.length > 0 && (
                  <Link href={clear} className={buttonClass('secondary', 'mt-4')}>
                    View all tenders
                  </Link>
                )}
              </div>
            ))}
          {result && (
            <CatalogPagination
              page={result.page}
              pageSize={result.page_size}
              total={result.total}
              hrefForPage={(page) => href(filters, view, { page: String(page) })}
            />
          )}
        </section>
      </div>
    </main>
  );
}
