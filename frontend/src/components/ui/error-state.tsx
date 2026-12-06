import { CircleAlert, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="flex items-center gap-2 font-medium" role="alert">
        <CircleAlert aria-hidden="true" className="size-4 text-destructive" />
        {message}
      </p>
      {onRetry && (
        <Button leadingIcon={RefreshCw} onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
