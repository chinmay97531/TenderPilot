'use client';

import { useQuery } from '@tanstack/react-query';
import { CircleCheck, CircleMinus } from 'lucide-react';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { getBackendStatus } from '@/services/status';

export function BackendStatus() {
  const query = useQuery({
    queryKey: ['backend-status'],
    queryFn: ({ signal }) => getBackendStatus(signal),
    refetchInterval: 30_000,
    retry: false,
    networkMode: 'always',
  });

  return (
    <section
      aria-labelledby="api-status"
      className="rounded-2xl border border-border bg-card p-6 text-card-foreground sm:p-8"
    >
      <h2 id="api-status" className="mb-5 text-sm font-semibold text-muted-foreground">
        Backend connectivity
      </h2>
      {query.isPending ? (
        <LoadingState layout="api" label="Checking API…" />
      ) : query.isError ? (
        <ErrorState
          message="Backend unavailable or health could not be confirmed."
          onRetry={() => void query.refetch()}
        />
      ) : query.data === 'degraded' ? (
        <p className="flex items-center gap-2 font-medium" role="status">
          <CircleMinus aria-hidden="true" className="size-5 text-warning" />
          Connected · dependencies unavailable
        </p>
      ) : (
        <p className="flex items-center gap-2 font-medium" role="status">
          <CircleCheck aria-hidden="true" className="size-5 text-success" />
          Connected · ready
        </p>
      )}
    </section>
  );
}
