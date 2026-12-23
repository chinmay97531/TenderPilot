import { tenderKind } from '@/features/tenders/catalog';
import type { Tender } from './types';
export const buckets = [
  'Closing today',
  'Within 24 hours',
  'Within 3 days',
  'Within 7 days',
  'Later deadlines',
];
const dayFormat = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata' });
export const istDay = (time: number) => dayFormat.format(time);
export const closing = (t: Tender) => Date.parse(t.closes_at ?? '') || Infinity;
export function urgency(t: Tender, now: number) {
  const end = closing(t);
  if (
    t.tender_type === 'reverse_auction' ||
    tenderKind({ source_key: t.source_key ?? '', reference_number: t.reference_number }) === 'R' ||
    t.status !== 'active' ||
    !Number.isFinite(end) ||
    end <= now
  )
    return -1;
  if (istDay(end) === istDay(now)) return 0;
  const hours = (end - now) / 3600000;
  return hours <= 24 ? 1 : hours <= 72 ? 2 : hours <= 168 ? 3 : 4;
}
