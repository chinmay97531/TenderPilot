import Link from 'next/link';
import { apiFailure } from '@/lib/api-client';
import { readOverview } from './catalog-api';
import { TenderEntry } from './tender-entry';

export async function CatalogOverview({
  development = false,
  demo = false,
}: {
  development?: boolean;
  demo?: boolean;
}) {
  const base = development ? '/development/tenders' : '/tenders';
  let result;
  try {
    result = await readOverview(development);
  } catch (error) {
    return (
      <div className="surface p-5">
        <p role="alert">{apiFailure(error, 'Catalog metrics are temporarily unavailable.')}</p>
        <a
          href={development ? '/development' : '/preview'}
          className="text-primary hover:underline"
        >
          Reload overview
        </a>
      </div>
    );
  }
  const metrics = [
    [
      demo
        ? 'Synthetic tenders'
        : development
          ? 'Accessible development tenders'
          : 'Public catalog tenders',
      result.total,
    ],
    ['Regular bids', result.bids],
    ['Reverse auctions', result.reverse_auctions],
    ['Upcoming deadlines', result.upcoming_deadlines],
    ...(development
      ? ([
          ['BOQ indicated', result.boq],
          ['Custom indicated', result.custom],
        ] as const)
      : []),
  ] as const;
  const distributions = [
    ['Sources', result.sources],
    ['Top ministries', result.ministries],
    ['Top departments', result.departments],
    ['Top categories', result.categories],
  ] as const;
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {metrics.map(([label, count]) => (
          <div key={label} className="glass flex flex-col-reverse p-4">
            <dt className="mt-1 text-sm text-muted-foreground">{label}</dt>
            <dd className="text-2xl font-semibold">{count.toLocaleString('en-IN')}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-4 sm:grid-cols-2">
        {distributions.map(([label, entries]) => (
          <section key={label} className="surface p-5">
            <h2 className="text-lg font-semibold">{label}</h2>
            {entries.length ? (
              <dl className="mt-2 divide-y divide-border text-sm">
                {entries.map(({ label, count }) => (
                  <div key={label} className="flex justify-between gap-3 py-1.5">
                    <dt>{label}</dt>
                    <dd>{count.toLocaleString('en-IN')}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="mt-2 text-muted-foreground">No catalog data available.</p>
            )}
          </section>
        ))}
      </div>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Recently observed tenders</h2>
        {result.recent.length ? (
          <ul className="surface divide-y divide-border">
            {result.recent.map((tender) => (
              <TenderEntry key={tender.id} tender={tender} compact base={base} />
            ))}
          </ul>
        ) : (
          <p className="surface p-5 text-muted-foreground">No accessible tenders.</p>
        )}
        <Link href={base} className="font-semibold text-primary hover:underline">
          Browse tenders
        </Link>
      </section>
    </div>
  );
}
