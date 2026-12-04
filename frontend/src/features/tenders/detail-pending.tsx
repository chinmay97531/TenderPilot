'use client';

import { useLinkStatus } from 'next/link';

export function DetailPending() {
  const { pending } = useLinkStatus();
  if (!pending) return null;
  return (
    <span role="status" className="ml-2 inline-flex items-center align-middle">
      <span aria-hidden="true" className="h-3 w-8 rounded bg-muted motion-safe:animate-pulse" />
      <span className="sr-only">Loading tender details…</span>
    </span>
  );
}
