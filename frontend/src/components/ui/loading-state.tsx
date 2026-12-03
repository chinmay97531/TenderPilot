import { LoaderCircle } from 'lucide-react';

export function LoadingState({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-2 font-medium" role="status">
      <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" />
      {label}
    </p>
  );
}
