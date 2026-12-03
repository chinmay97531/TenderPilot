import { LoadingState } from '@/components/ui/loading-state';

export default function LoadingTenders() {
  return (
    <main className="mx-auto max-w-6xl space-y-5 px-6 py-10 sm:px-10">
      <LoadingState label="Loading tender information…" />
      <div aria-hidden="true" className="h-44 rounded-xl bg-muted motion-safe:animate-pulse" />
    </main>
  );
}
