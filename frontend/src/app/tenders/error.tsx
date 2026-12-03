'use client';

import { ErrorState } from '@/components/ui/error-state';

export default function TenderError({ reset }: { reset: () => void }) {
  return (
    <main className="mx-auto max-w-5xl p-8">
      <ErrorState message="Tender information is temporarily unavailable." onRetry={reset} />
    </main>
  );
}
