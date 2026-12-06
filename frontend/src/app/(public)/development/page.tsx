import { PageHeading } from '@/components/ui/workspace';
import { Suspense } from 'react';
import { CatalogOverview } from '@/features/tenders/catalog-overview';
import { LatestLoading } from '@/features/tenders/latest-tenders';
import { BackendStatus } from '@/features/status/backend-status';
import { demoDisabled } from '@/lib/development-auth';

export default function DevelopmentOverview() {
  const demo = !demoDisabled();
  return (
    <main className="shell space-y-6 py-8" id="main-content">
      <PageHeading
        className="glass workspace-welcome"
        title={demo ? 'Synthetic tender walkthrough' : 'Development overview'}
      />
      {demo && (
        <p className="surface p-5">
          All notices, evidence and account data are fictional. Search the pump-kit tender, inspect
          the cited PDF, and sign in with the supplied bidder account to review eligibility and
          preparation. Use synthetic text only.
        </p>
      )}
      <Suspense fallback={<LatestLoading />}>
        <CatalogOverview development demo={demo} />
      </Suspense>
      {!demo && <BackendStatus />}
    </main>
  );
}
