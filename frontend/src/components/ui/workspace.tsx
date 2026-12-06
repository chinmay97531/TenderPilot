import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/utils';

export function PageHeading({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <header className={cn('page-heading', className)}>
      <div className="min-w-0 space-y-1.5">
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="page-heading-actions">{actions}</div>}
    </header>
  );
}

export function PanelHeading({ title, icon: Icon }: { title: string; icon: LucideIcon }) {
  return (
    <div className="panel-heading">
      <span className="panel-icon">
        <Icon size={17} aria-hidden="true" />
      </span>
      <h2>{title}</h2>
    </div>
  );
}
