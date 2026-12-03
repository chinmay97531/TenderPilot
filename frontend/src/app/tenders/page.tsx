import type { Metadata } from 'next';
import Link from 'next/link';
import { Search } from 'lucide-react';
import { TenderFilters } from '@/features/tenders/filters';
import {
  catalogParams,
  closingDate,
  listTenders,
  money,
  publishedDate,
  statusLabels,
} from '@/features/tenders/catalog';
import { ApiError } from '@/lib/api-client';

export const metadata: Metadata = { title: 'Explore tenders | TenderPilot' };

export default async function ExploreTenders({ searchParams }: PageProps<'/tenders'>) {
  const filters = catalogParams(await searchParams);
  let result;
  let error;
  try {
    result = await listTenders(filters);
  } catch (issue) {
    error =
      issue instanceof ApiError && issue.status === 422
        ? 'Check the filter values and make sure each range starts before it ends.'
        : 'The tender catalog is temporarily unavailable. Try refreshing the page.';
  }

  function pageLink(page: number) {
    const query = new URLSearchParams(filters);
    query.set('page', String(page));
    return '/tenders?' + query.toString();
  }

  return (
    <main className="mx-auto max-w-6xl space-y-7 px-6 py-10 sm:px-10">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Explore tenders</h1>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Search Indian procurement notices. Current coverage includes GeM bids published by NICSI.
        </p>
      </header>
      <TenderFilters values={filters} />
      {error && (
        <p role="alert" className="rounded-xl border border-border bg-card p-5 text-destructive">
          {error}
        </p>
      )}
      {result && (
        <section aria-label="Search results" className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {new Intl.NumberFormat('en-IN').format(result.total)}{' '}
            {result.total === 1 ? 'tender' : 'tenders'}
          </p>
          {!result.items.length ? (
            <div className="rounded-xl border border-border bg-card p-8 text-center">
              <Search aria-hidden="true" className="mx-auto mb-3 size-6 text-muted-foreground" />
              <h2 className="text-lg font-semibold">
                {result.total ? 'No tenders on this page' : 'No tenders found'}
              </h2>
              <p className="mx-auto mt-2 max-w-md text-muted-foreground">
                {filters.size
                  ? 'Clear filters or try a different search.'
                  : 'Published tenders will appear here once a source has been imported.'}
              </p>
              {filters.size > 0 && (
                <Link
                  href="/tenders"
                  className="mt-3 inline-block font-medium text-primary underline"
                >
                  View all tenders
                </Link>
              )}
            </div>
          ) : (
            <ul className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-card">
              {result.items.map((tender) => (
                <li key={tender.id} className="space-y-3 px-5 py-5 sm:px-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
                    <p className="break-all">
                      {tender.source_name} · {tender.reference_number}
                    </p>
                    <span className="font-medium text-success">{statusLabels[tender.status]}</span>
                  </div>
                  <h2 className="text-lg font-semibold">
                    <Link href={'/tenders/' + tender.id} className="text-primary hover:underline">
                      {tender.title}
                    </Link>
                  </h2>
                  {(tender.organization || tender.department) && (
                    <p className="text-muted-foreground">
                      {[tender.organization, tender.department].filter(Boolean).join(' · ')}
                    </p>
                  )}
                  <dl className="grid gap-x-8 gap-y-3 text-sm [grid-template-columns:repeat(auto-fit,minmax(135px,1fr))]">
                    {[
                      ['Closes', closingDate(tender.closes_at)],
                      ['Published', publishedDate(tender.published_on)],
                      ['Estimated value', money(tender.estimated_value)],
                      ['Earnest money deposit', money(tender.emd)],
                      [
                        'Location',
                        [tender.city, tender.state].filter(Boolean).join(', ') || 'Unavailable',
                      ],
                      ['Category', tender.category ?? 'Unavailable'],
                    ].map(([label, value]) => (
                      <div key={label}>
                        <dt className="text-muted-foreground">{label}</dt>
                        <dd className="mt-1 font-medium">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
          )}
          {(result.page > 1 || result.page * result.page_size < result.total) && (
            <nav aria-label="Tender results pages" className="flex flex-wrap items-center gap-5">
              {result.page > 1 && (
                <Link
                  href={pageLink(result.page - 1)}
                  className="font-medium text-primary underline"
                >
                  Previous page
                </Link>
              )}
              <span className="text-sm text-muted-foreground">Page {result.page}</span>
              {result.page < 5000 && result.page * result.page_size < result.total && (
                <Link
                  href={pageLink(result.page + 1)}
                  className="font-medium text-primary underline"
                >
                  Next page
                </Link>
              )}
            </nav>
          )}
        </section>
      )}
    </main>
  );
}
