import Link from 'next/link';
import { DetailPending } from './detail-pending';
import {
  ArrowUpRight,
  CalendarClock,
  CircleCheck,
  CircleHelp,
  CircleOff,
  ClipboardCheck,
  MapPin,
  Sparkles,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { TenderActions } from './tender-actions';
import {
  closingDate,
  formatQuantity,
  money,
  publishedDate,
  statusLabels,
  tenderKind,
  type Tender,
} from './catalog';

const statusStyles = {
  active: { icon: CircleCheck, className: 'text-success' },
  expired: { icon: CircleOff, className: 'text-muted-foreground' },
  cancelled: { icon: CircleOff, className: 'text-destructive' },
  unknown: { icon: CircleHelp, className: 'text-muted-foreground' },
};

export function TenderStatus({ status }: { status: Tender['status'] }) {
  const { icon: Icon, className } = statusStyles[status];
  return (
    <span className={cn('status-pill', className)}>
      <Icon size={15} aria-hidden="true" />
      {statusLabels[status]}
    </span>
  );
}

export function remainingTime(
  tender: Pick<Tender, 'status' | 'closes_at'> &
    Partial<Pick<Tender, 'source_key' | 'reference_number' | 'tender_type'>>,
  now = Date.now(),
) {
  if (
    tender.status !== 'active' ||
    !tender.closes_at ||
    (tender.source_key === 'gem' &&
      tender.reference_number &&
      tenderKind({ source_key: tender.source_key, reference_number: tender.reference_number }) ===
        'R') ||
    tender.tender_type === 'reverse_auction'
  )
    return null;
  const remaining = Date.parse(tender.closes_at) - now;
  if (!Number.isFinite(remaining)) return null;
  if (remaining <= 0) return 'Deadline passed';
  const hours = Math.ceil(remaining / 3_600_000);
  if (hours === 1) return 'Less than 1 hour left';
  if (hours < 24) return `${hours} hours left`;
  const days = Math.ceil(remaining / 86_400_000);
  return days === 1 ? '1 day left' : `${days} days left`;
}

export const disclosed = (text: string | null | undefined) => text || 'Not disclosed';

export function TenderEntry({
  tender,
  card = false,
  compact = false,
  base = '/tenders',
}: {
  tender: Tender;
  card?: boolean;
  compact?: boolean;
  base?: string;
}) {
  const remaining = remainingTime(tender);
  const kind = tenderKind(tender);
  return (
    <li className={cn('tender-entry min-w-0 p-4 sm:p-5', card && 'glass interactive')}>
      <div
        className={cn('grid gap-4', !card && 'lg:grid-cols-[minmax(0,1fr)_minmax(13rem,0.55fr)]')}
      >
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="rounded-md border border-border bg-muted px-2 py-0.5 text-xs font-semibold text-primary">
              {tender.source_name}
            </span>
            <span className="break-words font-mono text-xs text-muted-foreground">
              {tender.reference_number}
            </span>
            {kind && (
              <span className="text-xs text-muted-foreground">
                {kind === 'R' ? 'Reverse auction' : 'Bid'}
              </span>
            )}
            {tender.is_boq && <span className="text-xs">BOQ</span>}
            {tender.is_custom && <span className="text-xs">Custom</span>}
          </div>
          <h2 className="text-lg leading-snug font-semibold break-words">
            <Link href={base + '/' + tender.id} className="hover:text-primary hover:underline">
              {tender.title}
              <DetailPending />
            </Link>
          </h2>
          <p className="text-sm text-muted-foreground break-words">
            {disclosed(
              [
                tender.ministry,
                tender.organization !== tender.ministry ? tender.organization : null,
                tender.department && tender.department !== tender.organization
                  ? tender.department
                  : null,
              ]
                .filter(Boolean)
                .join(' · '),
            )}
          </p>
          <p className="flex items-start gap-1.5 text-sm text-muted-foreground">
            <MapPin size={15} aria-hidden="true" className="mt-0.5 shrink-0" />
            {disclosed([tender.city, tender.state].filter(Boolean).join(', '))}
          </p>
          {tender.category && <p className="status-pill">{tender.category}</p>}
        </div>
        <div className={cn('space-y-3', !card && 'lg:border-l lg:border-border lg:pl-5')}>
          <TenderStatus status={tender.status} />
          <div className="flex items-start gap-2 text-sm">
            <CalendarClock size={17} className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
            <div>
              <span className="block font-medium">
                {tender.closes_at ? closingDate(tender.closes_at) : 'Deadline not disclosed'}
              </span>
              {remaining && <span className="text-muted-foreground">{remaining}</span>}
            </div>
          </div>
          <dl className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
            <div>
              <dt className="text-muted-foreground">Estimated value</dt>
              <dd className="font-medium">
                {tender.estimated_value === null ? 'Not disclosed' : money(tender.estimated_value)}
              </dd>
            </div>
            {!compact && (
              <div>
                <dt className="text-muted-foreground">EMD</dt>
                <dd className="font-medium">
                  {tender.emd === null ? 'Not disclosed' : money(tender.emd)}
                </dd>
              </div>
            )}
          </dl>
        </div>
      </div>
      {!compact && (
        <div className="mt-3 flex flex-col items-start gap-2 border-t border-border pt-3 text-sm sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <p className="text-muted-foreground">
            {tender.starts_at || tender.starts_on
              ? 'Starts ' +
                (tender.starts_at ? closingDate(tender.starts_at) : publishedDate(tender.starts_on))
              : tender.published_on
                ? 'Published ' + publishedDate(tender.published_on)
                : null}

            {tender.quantity !== null && (
              <span className="block">Quantity {formatQuantity(tender.quantity)}</span>
            )}
            {tender.parent_reference && (
              <span className="block">Parent {tender.parent_reference}</span>
            )}
            <a href={tender.official_url} className="block text-primary hover:underline">
              Official source
            </a>
          </p>
          <Link
            href={base + '/' + tender.id}
            aria-label={'View details for ' + tender.title}
            className="inline-flex min-h-11 items-center font-semibold text-primary hover:underline"
          >
            <ArrowUpRight size={16} aria-hidden="true" /> View details <DetailPending />
          </Link>
        </div>
      )}
      {!compact && base === '/tenders' && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <TenderActions tender={tender.id} recordView={false} />
          <Link className="control" href={'/assistant?tender=' + tender.id}>
            <Sparkles size={16} aria-hidden="true" /> Ask AI
          </Link>
          {tender.status === 'active' && (
            <Link className="control" href={base + '/' + tender.id + '/eligibility'}>
              <ClipboardCheck size={16} aria-hidden="true" /> Assess eligibility
            </Link>
          )}
        </div>
      )}
    </li>
  );
}
