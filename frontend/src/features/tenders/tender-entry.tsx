import Link from 'next/link';
import { DetailPending } from './detail-pending';
import {
  ArrowUpRight,
  CalendarClock,
  CircleCheck,
  CircleHelp,
  CircleOff,
  ClipboardCheck,
  ChevronDown,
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
  const href = base + '/' + tender.id;
  const buyer = tender.organization || tender.department || tender.ministry;
  const urgent = remaining && /hour|^[1-3] days? left/.test(remaining);
  return (
    <li className={cn('tender-entry min-w-0 p-4 sm:p-5', card && 'glass interactive')}>
      <div className="flex flex-wrap items-center gap-2">
        <TenderStatus status={tender.status} />
        <span className="text-xs text-muted-foreground">
          {tender.source_name} {kind === 'R' ? '· Reverse auction' : kind === 'B' ? '· Bid' : ''}
        </span>
        {tender.is_boq && <span className="status-pill">BOQ</span>}
        {tender.is_custom && <span className="status-pill">Custom</span>}
      </div>
      <h2 className="mt-3 text-lg leading-snug font-semibold">
        <Link
          href={href}
          title={tender.title}
          className="line-clamp-2 hover:text-primary hover:underline"
        >
          {tender.title}
          <DetailPending />
        </Link>
      </h2>
      <p className="mt-1 text-sm text-muted-foreground">{buyer || 'Buyer not disclosed'}</p>
      <div className="my-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        {tender.estimated_value !== null && <strong>Est. {money(tender.estimated_value)}</strong>}
        <span className="inline-flex items-center gap-2">
          <CalendarClock size={16} className="shrink-0 text-primary" aria-hidden />
          {tender.closes_at
            ? 'Deadline · ' + closingDate(tender.closes_at)
            : 'Deadline not disclosed'}
        </span>
        {remaining && (
          <span className={urgent ? 'text-warning' : 'text-muted-foreground'}>{remaining}</span>
        )}
      </div>
      {!compact && (
        <>
          <details className="notice-more">
            <summary className="flex min-h-10 items-center gap-2 text-sm text-muted-foreground">
              <ChevronDown size={15} aria-hidden /> {tender.reference_number}
            </summary>
            <dl className="my-2 grid gap-2 text-sm">
              {[
                ['Ministry', tender.ministry],
                ['Department', tender.department],
                ['Category', tender.category],
                ['Location', [tender.city, tender.state].filter(Boolean).join(', ')],
                ['Quantity', tender.quantity && formatQuantity(tender.quantity)],
                ['Deposit (EMD)', tender.emd && money(tender.emd)],
                ['Published', tender.published_on && publishedDate(tender.published_on)],
                [
                  'Starts',
                  tender.starts_at
                    ? closingDate(tender.starts_at)
                    : tender.starts_on && publishedDate(tender.starts_on),
                ],
                ['Parent', tender.parent_reference],
              ].map(
                ([label, value]) =>
                  value && (
                    <div key={label}>
                      <dt className="text-muted-foreground">{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ),
              )}
            </dl>
            <div className="flex flex-wrap items-center gap-3 text-sm text-primary">
              <a className="py-3 hover:underline" href={tender.official_url}>
                Official source
              </a>
              {base === '/tenders' && (
                <>
                  <Link className="control" href={'/assistant?tender=' + tender.id}>
                    <Sparkles size={16} aria-hidden />
                    Ask AI
                  </Link>
                  {tender.status === 'active' && (
                    <Link className="control" href={href + '/eligibility'}>
                      <ClipboardCheck size={16} aria-hidden />
                      Assess eligibility
                    </Link>
                  )}
                </>
              )}
            </div>
          </details>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2 text-sm">
            {base === '/tenders' && <TenderActions tender={tender.id} recordView={false} />}
            <Link
              href={href}
              aria-label={'View details for ' + tender.title}
              className="inline-flex min-h-11 items-center gap-1 font-semibold text-primary hover:underline"
            >
              View details <ArrowUpRight size={16} aria-hidden />
              <DetailPending />
            </Link>
          </div>
        </>
      )}
    </li>
  );
}
