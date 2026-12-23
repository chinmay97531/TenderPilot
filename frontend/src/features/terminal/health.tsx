import { Database, Radio, Files, History, Landmark } from 'lucide-react';
import Link from 'next/link';
import { closingDate, overview } from '@/features/tenders/catalog';
import type { z } from 'zod';
import s from './terminal.module.css';

export function Health({
  data,
  pending = false,
}: {
  data?: z.infer<typeof overview>;
  pending?: boolean;
}) {
  const rows = data?.freshness ?? [];
  const covered = rows.length > 0 && rows.reduce((n, r) => n + r.total, 0) === data?.total;
  const active = covered ? rows.reduce((n, r) => n + r.active, 0) : undefined;
  const docs =
    covered && rows.every((r) => r.documented_notices !== undefined)
      ? rows.reduce((n, r) => n + (r.documented_notices ?? 0), 0)
      : undefined;
  const sync = rows.length === 1 ? rows[0].last_success : null;
  const stats = [
    { icon: Database, label: 'Indexed notices', value: data?.total, query: '' },
    { icon: Radio, label: 'Active notices', value: active, query: '?status=active' },
    { icon: Landmark, label: 'Sources', value: covered ? rows.length : undefined, query: '' },
    { icon: Files, label: 'With documents', value: docs, query: '' },
    {
      icon: History,
      label: rows.length > 1 ? 'Sync by source' : 'Last successful sync',
      value: sync ? closingDate(sync) : rows.length > 1 ? 'See below' : undefined,
      query: '',
    },
  ];
  return (
    <section aria-label="Catalog health" aria-busy={pending} className={s.health}>
      <div>
        {stats.map(({ icon: Icon, label, value, query }) => (
          <Link key={label} href={'/tenders' + query} prefetch={false}>
            <Icon aria-hidden size={21} />
            <span>
              {label}
              <strong>{value?.toLocaleString('en-IN') ?? '—'}</strong>
            </span>
          </Link>
        ))}
      </div>
      <div role="status">
        {pending ? (
          <span className="ghost-line block w-1/3 h-4">
            <span className="sr-only">Checking the catalog…</span>
          </span>
        ) : !rows.length ? (
          'Source status unavailable. The archived walkthrough is still available.'
        ) : (
          rows.map((r) => (
            <details key={r.source}>
              <summary className={r.stale || r.status !== 'succeeded' ? s.warn : undefined}>
                {r.source === 'gem' ? 'GeM' : r.source} ·{' '}
                {r.stale ? 'Delayed' : 'Last observed ' + closingDate(r.latest_observation)} ·{' '}
                {r.repeated_failures
                  ? 'Repeated failures'
                  : r.attempt_overdue
                    ? 'Overdue'
                    : 'Job ' + r.status}
              </summary>
              <p>
                Observed {closingDate(r.latest_observation)} · Last attempt{' '}
                {closingDate(r.last_attempt)} · Last success {closingDate(r.last_success)} · Last
                completed document {closingDate(r.last_document_processed)}. Jobs can cover only
                part of the catalog. Confirm deadlines with the issuer.
              </p>
            </details>
          ))
        )}
      </div>
    </section>
  );
}
