'use client';

import { ErrorState } from '@/components/ui/error-state';

export default function TenderError({ reset }: { reset: () => void }) {
  return (
    <main id="main-content" className="shell py-10">
      <div className="surface p-6">
        <ErrorState message="Tender information is temporarily unavailable." onRetry={reset} />
      </div>
    </main>
  );
}
