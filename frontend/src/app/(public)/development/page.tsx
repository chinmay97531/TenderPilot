import { Suspense } from 'react';
import { CatalogOverview } from '@/features/tenders/catalog-overview';
import { LatestLoading } from '@/features/tenders/latest-tenders';
import { BackendStatus } from '@/features/status/backend-status';

export default function DevelopmentOverview() {
  return (
    <main className="shell space-y-6 py-8" id="main-content">
      <h1 className="text-3xl font-semibold">Development overview</h1>
      <Suspense fallback={<LatestLoading />}>
        <CatalogOverview development />
      </Suspense>
      <BackendStatus />
    </main>
  );
}
