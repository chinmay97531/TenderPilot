import { LoadingState } from '@/components/ui/loading-state';

export default function Loading() {
  return (
    <main id="main-content" className="shell py-8">
      <LoadingState label="Loading document information…" />
    </main>
  );
}
