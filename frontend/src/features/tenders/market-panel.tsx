import Link from 'next/link';
import {
  ArrowRight,
  Bookmark,
  CalendarClock,
  Files,
  Library,
  Zap,
  type LucideIcon,
} from 'lucide-react';
import type { Pulse } from './pulse';
import { closingDate } from './catalog';

function StatCard({
  icon: Icon,
  label,
  value,
  href,
}: {
  icon: LucideIcon;
  label: string;
  value?: number | string;
  href: string;
}) {
  return (
    <Link prefetch={false} className="stat glass interactive" href={href}>
      <Icon aria-hidden size={21} />
      <div>
        <strong>
          {value === undefined ? (
            <span aria-label="Unavailable">—</span>
          ) : (
            value.toLocaleString('en-IN')
          )}
        </strong>
        <span>{label}</span>
      </div>
    </Link>
  );
}

export function MarketPanel({ pulse, saved }: { pulse: Pulse; saved?: string }) {
  const { metrics, categories, items } = pulse;
  return (
    <div className="market">
      <div className="market-stats">
        {metrics.map(({ label, value, query }, i) => (
          <StatCard
            key={label}
            icon={[Files, Zap, CalendarClock][i]}
            label={label}
            value={value}
            href={'/tenders?' + query}
          />
        ))}
        {saved === undefined ? (
          <StatCard label="All notices" value={pulse.total} icon={Library} href="/tenders" />
        ) : (
          <StatCard label="Saved tenders" value={saved} icon={Bookmark} href="#saved-tenders" />
        )}
      </div>
      <div className="market-body">
        <section className="glass workspace-panel">
          <h2>{pulse.breakdown}</h2>
          {categories?.length ? (
            <dl className="rankings">
              {categories.slice(0, 4).map(({ label, count }) => (
                <div key={label}>
                  <dt className="truncate" title={label}>
                    {label}
                  </dt>
                  <dd>
                    {count.toLocaleString('en-IN')}
                    <span aria-hidden className="bar">
                      <span
                        style={{ width: (100 * count) / Math.max(1, categories[0].count) + '%' }}
                      />
                    </span>
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="workspace-empty">Breakdown unavailable.</p>
          )}
        </section>
        <section className="glass workspace-panel">
          <header className="flex items-center justify-between gap-2">
            <h2>Recent tenders</h2>
            <Link
              href="/tenders?sort=recent"
              className="inline-flex items-center gap-1 text-sm text-primary"
            >
              View all <ArrowRight size={15} />
            </Link>
          </header>
          {items?.length ? (
            <ul className="recent">
              {items.map((item) => (
                <li key={item.id}>
                  <Link prefetch={false} href={'/tenders/' + item.id}>
                    <div className="min-w-0">
                      <p className="truncate font-medium" title={item.title}>
                        {item.title}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">{item.buyer}</p>
                    </div>
                    {item.closes_at && (
                      <time dateTime={item.closes_at} title={closingDate(item.closes_at)}>
                        Deadline {closingDate(item.closes_at).split(',')[0]}
                      </time>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="workspace-empty">
              {items ? 'No published tenders.' : 'Recent tenders unavailable.'}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
