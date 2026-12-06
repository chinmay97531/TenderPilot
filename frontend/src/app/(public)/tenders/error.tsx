'use client';

import { BrandLogo } from '@/components/ui/brand-logo';
import { ErrorState } from '@/components/ui/error-state';

export default function TenderError({ reset }: { reset: () => void }) {
  return (
    <main id="main-content" className="shell py-10">
      <div className="surface space-y-3 p-6">
        <BrandLogo size={34} />
        <ErrorState message="Tender information is temporarily unavailable." onRetry={reset} />
      </div>
    </main>
  );
}
