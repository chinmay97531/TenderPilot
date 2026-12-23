import { LoadingState } from '@/components/ui/loading-state';

export default function LoadingTenders() {
  return (
    <main id="main-content" className="shell space-y-5 pt-10 pb-12">
      <LoadingState layout="tenders" label="Loading tender information…" />
      <div aria-hidden="true" className="surface space-y-5 p-6 motion-safe:animate-pulse">
        {[1, 2, 3].map((item) => (
          <div key={item} className="border-b border-border pb-5 last:border-0">
            <div className="h-5 max-w-lg rounded bg-muted" />
            <div className="mt-3 h-4 max-w-xs rounded bg-muted" />
          </div>
        ))}
      </div>
    </main>
  );
}
