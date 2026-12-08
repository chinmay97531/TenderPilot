import Link from 'next/link';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { buttonClass } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import {
  hasNextPage,
  pageWindow,
  resultRange,
  totalPages,
} from '@/features/tenders/catalog-pagination';

const format = new Intl.NumberFormat('en-IN');

type CatalogPaginationProps = {
  page: number;
  pageSize: number;
  total: number;
  hrefForPage: (page: number) => string;
};

function PageControl({
  label,
  href,
  enabled,
  icon: Icon,
  iconPosition,
}: {
  label: string;
  href: string;
  enabled: boolean;
  icon: typeof ChevronLeft;
  iconPosition: 'start' | 'end';
}) {
  const className = buttonClass(
    'secondary',
    cn('px-3', !enabled && 'pointer-events-none opacity-55'),
  );
  const content = (
    <>
      {iconPosition === 'start' && <Icon size={16} aria-hidden="true" />}
      {label}
      {iconPosition === 'end' && <Icon size={16} aria-hidden="true" />}
    </>
  );
  if (!enabled) {
    return (
      <span className={className} aria-disabled="true">
        {content}
      </span>
    );
  }
  return (
    <Link className={className} href={href}>
      {content}
    </Link>
  );
}

export function CatalogPagination({
  page,
  pageSize,
  total,
  hrefForPage,
}: CatalogPaginationProps) {
  if (total <= 0) return null;

  const pages = totalPages(total, pageSize);
  const { start, end } = resultRange(page, pageSize, total);
  const window = pageWindow(page, pages);
  const previous = page > 1;
  const next = hasNextPage(page, pageSize, total);
  const anchor = (target: number) => hrefForPage(target) + '#catalog-results';

  return (
    <nav
      aria-label="Tender results pages"
      className="glass flex flex-col gap-3 p-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"
    >
      <p className="text-sm text-muted-foreground">
        Showing {format.format(start)}–{format.format(end)} of {format.format(total)}
      </p>
      <div className="flex flex-wrap items-center justify-center gap-1.5">
        {window.map((item, index) =>
          item === '…' ? (
            <span
              key={`ellipsis-${index}`}
              className="inline-flex min-h-11 min-w-10 items-center justify-center px-1 text-sm text-muted-foreground"
              aria-hidden="true"
            >
              …
            </span>
          ) : (
            <Link
              key={item}
              href={anchor(item)}
              aria-label={`Page ${item}`}
              aria-current={item === page ? 'page' : undefined}
              className={buttonClass(
                'ghost',
                cn(
                  'min-w-11 px-3',
                  item === page && 'bg-muted font-semibold text-primary',
                ),
              )}
            >
              {format.format(item)}
            </Link>
          ),
        )}
      </div>
      <div className="flex flex-wrap items-center justify-center gap-2 sm:justify-end">
        <PageControl
          label="Previous"
          href={anchor(page - 1)}
          enabled={previous}
          icon={ChevronLeft}
          iconPosition="start"
        />
        <PageControl
          label="Next"
          href={anchor(page + 1)}
          enabled={next}
          icon={ChevronRight}
          iconPosition="end"
        />
      </div>
    </nav>
  );
}
