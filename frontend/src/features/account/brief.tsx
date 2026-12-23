import Image from 'next/image';
import { Layers, CalendarClock } from 'lucide-react';
import { useState, useEffect } from 'react';
import { closingDate } from '@/features/tenders/catalog';
import type { Tender } from './types';
export function Artwork({ t }: { t: Tender }) {
  const words = t.category + ' ' + t.title;
  const asset = /solar|energy/i.test(words)
    ? '1509391366360-2e959784a276'
    : /medical|hospital|health/i.test(words)
      ? '1519494026892-80bbd2d6fd0d'
      : /civil|road|construct|infra/i.test(words)
        ? '1504307651254-35680f356dfd'
        : /tech|comput|software|data/i.test(words)
          ? '1558494949-ef010cbdcc31'
          : /school|education/i.test(words)
            ? '1481627834876-b7833e8f5570'
            : /farm|agri/i.test(words)
              ? '1500382017468-9049fed747ef'
              : /industrial|pump|machin/i.test(words)
                ? '1581091226825-a6a2a5aee158'
                : null;
  return asset ? (
    <Image
      className="desk-art"
      src={'/sectors/' + asset + '.webp'}
      width={94}
      height={76}
      alt=""
      unoptimized
    />
  ) : (
    <span className="desk-art">
      <Layers aria-hidden />
    </span>
  );
}
export function Facts({ t }: { t: Tender }) {
  return (
    <div className="facts">
      <span>{t.source_name || 'Source unavailable'}</span>
      <span>
        <CalendarClock size={14} />
        {t.closes_at ? closingDate(t.closes_at) : 'Deadline unknown'}
      </span>
      {t.estimated_value != null && (
        <span>₹{Number(t.estimated_value).toLocaleString('en-IN')}</span>
      )}
    </div>
  );
}
export function useClock(rows: Tender[] = []) {
  const [now, setNow] = useState(Date.now);
  // Refresh on the next minute, IST date boundary or exact closing instant.
  const next = Math.min(
    (Math.floor(now / 60000) + 1) * 60000,
    ...rows.map((t) => Date.parse(t.closes_at ?? '')).filter((end) => end > now),
  );
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const timer = setTimeout(tick, Math.max(0, next - Date.now()));
    document.addEventListener('visibilitychange', tick);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', tick);
    };
  }, [next]);
  return now;
}
