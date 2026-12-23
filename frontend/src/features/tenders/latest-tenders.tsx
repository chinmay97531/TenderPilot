import Link from 'next/link';
import { connection } from 'next/server';
import { LoadingState } from '@/components/ui/loading-state';
import { latestObserved } from './catalog-api';
import { apiFailure } from '@/lib/api-client';
import { TenderEntry } from './tender-entry';

export function LatestLoading() {
  return (
    <div className="surface min-h-36 p-6">
      <LoadingState layout="tenders" label="Loading latest tenders…" />
    </div>
  );
}

export async function LatestTenders() {
  await connection();
  let result;
  try {
    result = await latestObserved();
  } catch (error) {
    return (
      <div className="surface p-6">
        <p role="alert">{apiFailure(error, 'Latest tenders are temporarily unavailable.')}</p>
        <Link
          href="/tenders"
          className="mt-3 inline-flex min-h-11 items-center font-medium text-primary hover:underline"
        >
          Retry in the catalog
        </Link>
      </div>
    );
  }

  if (!result.items.length)
    return (
      <p className="surface p-6 text-muted-foreground">
        New tender notices will appear here when they are available.
      </p>
    );

  return (
    <ul className="grid gap-4 md:grid-cols-3">
      {result.items.map((tender) => (
        <TenderEntry key={tender.id} tender={tender} card />
      ))}
    </ul>
  );
}
