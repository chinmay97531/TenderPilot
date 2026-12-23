'use client';
import { usePathname } from 'next/navigation';
import { LoadingState } from '@/components/ui/loading-state';
export default function Loading() {
  const route = usePathname().split('/').at(-1);
  return (
    <main className="shell py-8" id="main-content">
      <LoadingState layout={route} label="Opening workspace…" />
    </main>
  );
}
