import type { Metadata } from 'next';
import Link from 'next/link';
import { LayoutGrid, List, Search, X } from 'lucide-react';
import { Button, buttonClass } from '@/components/ui/button';
import { TenderFilters, fields, selects } from '@/features/tenders/filters';
import { catalogHref, catalogLocation } from '@/features/tenders/catalog-navigation';
import { listTenders } from '@/features/tenders/catalog';
import { TenderEntry } from '@/features/tenders/tender-entry';
import { ApiError } from '@/lib/api-client';

export const metadata: Metadata = { title: 'Explore tenders | TenderPilot' };

export default async function ExploreTenders({ searchParams }: PageProps<'/tenders'>) {
  const { filters, view } = catalogLocation(await searchParams);
  let result;
  let error;
  try {
    result = await listTenders(filters);
  } catch (issue) {
    error =
      issue instanceof ApiError && issue.status === 422
        ? 'Check the filter values and make sure each range starts before it ends.'
        : 'The tender catalog is temporarily unavailable.';
  }

  const active = [...filters].filter(
    ([key, value]) => key !== 'page' && (key !== 'sort' || value !== 'closing'),
  );
  const clear = catalogHref(new URLSearchParams(), view);
  const removable = (key: string) => catalogHref(filters, view, { [key]: null, page: null });

  return (
    <main id="main-content" className="shell space-y-6 pt-10 pb-14">
      <header>
        <h1 className="text-[clamp(2rem,5vw,2.5rem)] font-semibold tracking-tight">
          Explore tenders
        </h1>
        <p className="mt-1.5 max-w-2xl text-muted-foreground">
          Search Indian procurement notices. The current catalog covers GeM bids published by NICSI.
        </p>
      </header>
      <form action="/tenders" method="get" className="glass flex flex-wrap items-center gap-2 p-2">
        {[...filters]
          .filter(([key]) => key !== 'q' && key !== 'page')
          .map(([key, value]) => (
            <input key={key} type="hidden" name={key} value={value} />
          ))}
        {view === 'cards' && <input type="hidden" name="view" value="cards" />}
        <label className="flex min-w-44 flex-1 items-center gap-2 pl-2">
          <Search size={19} className="shrink-0 text-primary" aria-hidden="true" />
          <span className="sr-only">Keyword or tender reference</span>
          <input
            className="min-h-11 min-w-0 flex-1 rounded-md bg-transparent px-1 text-sm placeholder:text-muted-foreground"
            name="q"
            maxLength={180}
            defaultValue={filters.get('q') ?? ''}
            placeholder="Keyword or reference"
          />
        </label>
        {filters.has('q') && (
          <Link href={removable('q')} className={buttonClass('ghost', 'px-2')}>
            Clear search
          </Link>
        )}
        <Button type="submit" variant="primary">
          Search tenders
        </Button>
      </form>

      <div className="grid gap-5 lg:grid-cols-[16rem_minmax(0,1fr)] lg:gap-7">
        <TenderFilters key={filters.toString()} values={filters} view={view} />
        <section aria-label="Search results" className="min-w-0 space-y-4">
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
                Clear all
              </Link>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm font-medium text-muted-foreground">
              {result
                ? `${new Intl.NumberFormat('en-IN').format(result.total)} ${result.total === 1 ? 'tender' : 'tenders'}`
                : 'Catalog results'}
            </p>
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
                  href={catalogHref(filters, mode)}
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
                href={catalogHref(filters, view)}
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
                  view === 'cards' ? 'grid gap-4 md:grid-cols-2' : 'surface divide-y divide-border'
                }
              >
                {result.items.map((item) => (
                  <TenderEntry key={item.id} tender={item} card={view === 'cards'} />
                ))}
              </ul>
            ) : (
              <div className="surface p-7">
                <Search size={24} className="mb-3 text-primary" aria-hidden="true" />
                <h2 className="text-lg font-semibold">
                  {result.total ? 'No tenders on this page' : 'No tenders found'}
                </h2>
                <p className="mt-1 text-muted-foreground">
                  {filters.size
                    ? 'Clear filters or try a different search.'
                    : 'Published tenders will appear here once a source has been imported.'}
                </p>
                {filters.size > 0 && (
                  <Link href={clear} className={buttonClass('secondary', 'mt-4')}>
                    View all tenders
                  </Link>
                )}
              </div>
            ))}
          {result &&
            (result.page > 1 ||
              (result.page < 5000 && result.page * result.page_size < result.total)) && (
              <nav
                aria-label="Tender results pages"
                className="flex flex-wrap items-center gap-3 py-2"
              >
                {result.page > 1 && (
                  <Link
                    className={buttonClass()}
                    href={catalogHref(filters, view, { page: String(result.page - 1) })}
                  >
                    Previous page
                  </Link>
                )}
                <span className="text-sm text-muted-foreground">Page {result.page}</span>
                {result.page < 5000 && result.page * result.page_size < result.total && (
                  <Link
                    className={buttonClass()}
                    href={catalogHref(filters, view, { page: String(result.page + 1) })}
                  >
                    Next page
                  </Link>
                )}
              </nav>
            )}
        </section>
      </div>
    </main>
  );
}
