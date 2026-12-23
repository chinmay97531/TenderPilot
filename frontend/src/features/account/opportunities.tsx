'use client';
import { useState } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  Bookmark,
  BookmarkCheck,
  CalendarDays,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  List,
  LayoutGrid,
  GitBranch,
  Search,
  FileSearch,
  ShieldCheck,
  ArrowUpRight,
  Plus,
  Settings,
  RotateCcw,
} from 'lucide-react';
import { Button, buttonClass } from '@/components/ui/button';
import { LoadingState } from '@/components/ui/loading-state';
import { ErrorState } from '@/components/ui/error-state';
import { label, type Tender } from './types';
import { accountRequest } from './client';
import { Artwork, Facts, useClock } from './brief';
import { buckets, closing, istDay, urgency } from './deadlines';
import type { RecommendationItem, SavedItem } from './workspace-home';

function usePages<T>(endpoint: string, user: string, enabled = true) {
  return useInfiniteQuery({
    queryKey: ['opportunities', user, endpoint],
    enabled,
    initialPageParam: 0,
    queryFn: ({ pageParam }) => accountRequest<T[]>(endpoint + '?limit=20&offset=' + pageParam),
    getNextPageParam: (page, _, offset) =>
      page.length === 20 && offset < 5000 ? offset + 20 : undefined,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
}
function Calendar({
  rows,
  today,
  day,
  onChange,
}: {
  rows: Tender[];
  today: string;
  day: string;
  onChange: (value: string) => void;
}) {
  const [month, setMonth] = useState((day || today).slice(0, 7));
  const first = new Date(month + '-01T00:00:00Z');
  const start = first.getUTCDay();
  const shift = (by: number) =>
    new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + by, 1));
  return (
    <aside className="pane self-start">
      <div className="pane-head">
        <h2>
          {first.toLocaleDateString('en-IN', { timeZone: 'UTC', month: 'long', year: 'numeric' })}
        </h2>
        {[-1, 1].map((v) => (
          <Button
            key={v}
            iconOnly
            title={v < 0 ? 'Previous month' : 'Next month'}
            aria-label={v < 0 ? 'Previous month' : 'Next month'}
            onClick={() => {
              setMonth(shift(v).toISOString().slice(0, 7));
              onChange('');
            }}
            leadingIcon={v < 0 ? ChevronLeft : ChevronRight}
          />
        ))}
      </div>
      <div className="month">
        {['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map((d) => (
          <span key={d}>{d}</span>
        ))}
        {Array.from({ length: (+shift(1) - +first) / 86400000 }, (_, i) => {
          const date = month + '-' + String(i + 1).padStart(2, '0');
          const count = rows.filter((t) => istDay(closing(t)) === date).length;
          return (
            <button
              key={date}
              style={{ gridColumn: i === 0 ? start + 1 : undefined }}
              aria-label={
                String(i + 1) +
                ' ' +
                first.toLocaleDateString('en-IN', {
                  timeZone: 'UTC',
                  month: 'long',
                  year: 'numeric',
                }) +
                ' · ' +
                count +
                ' closing'
              }
              aria-current={today === date ? 'date' : undefined}
              aria-pressed={date === day}
              disabled={!count}
              onClick={() => onChange(date === day ? '' : date)}
            >
              {i + 1}
              {count > 0 && <i />}
            </button>
          );
        })}
      </div>
      <p className="mt-4 text-sm">Select a marked day to filter · IST</p>
    </aside>
  );
}

export function Opportunities({ screen, userId }: { screen: string; userId: string }) {
  const saved = usePages<SavedItem>('saved-tenders', userId);
  const rec = screen === 'recommendations',
    deadlines = screen === 'deadlines';
  const suggestions = usePages<RecommendationItem>('recommendations', userId, rec);
  const result = rec ? suggestions : saved;
  const now = useClock(saved.data?.pages.flat().map((r) => r.tender));
  const params = useSearchParams();
  const get = (key: string) => params.get(key) || '';
  function change(key: string, value: string) {
    const next = new URLSearchParams(window.location.search);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== 'day') next.delete('day');
    window.history.replaceState(null, '', window.location.pathname + (next.size ? '?' + next : ''));
  }
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [changes, setChanges] = useState<Record<string, boolean>>({});
  const savedRows = saved.data?.pages.flat() ?? [];
  const stored = new Map(savedRows.map((row) => [row.tender.id, row]));
  async function toggle(t: Tender) {
    setBusy(t.id);
    setError('');
    try {
      const path = 'saved-tenders/' + t.id;
      const exists =
        changes[t.id] ??
        (stored.has(t.id) ||
          (!!saved.hasNextPage && (await accountRequest<{ saved: boolean }>(path)).saved));
      await accountRequest(path, exists ? 'DELETE' : 'PUT');
      setChanges((prev) => ({ ...prev, [t.id]: !exists }));
      if (!rec) await saved.refetch();
    } catch {
      setError('Could not update your saved tenders. Please retry.');
    } finally {
      setBusy('');
    }
  }
  const layout = get('view') || (deadlines ? 'List' : 'Grid');
  const list: (SavedItem | RecommendationItem)[] = rec
    ? (suggestions.data?.pages.flat() ?? [])
    : savedRows;
  const select = (name: string, key: string, choices: string[]) => (
    <select
      className="control"
      aria-label={name}
      value={get(key)}
      onChange={(e) => change(key, e.target.value)}
    >
      <option value="">{name}</option>
      {choices.map((v) => (
        <option key={v}>{v}</option>
      ))}
    </select>
  );
  const choices = (key: 'source_name' | 'category' | 'status') =>
    Array.from(new Set(list.map((r) => r.tender[key]).filter((v): v is string => !!v)));
  const rows = list.filter(
    ({ tender: t }) =>
      (rec || changes[t.id] !== false) &&
      (!deadlines || urgency(t, now) >= 0) &&
      (!get('category') || get('category') === t.category) &&
      (!get('source') || get('source') === t.source_name) &&
      (!get('status') || get('status') === t.status) &&
      (!get('due') || get('due') === buckets[urgency(t, now)]) &&
      [t.title, t.reference_number, t.organization, t.state]
        .join(' ')
        .toLowerCase()
        .includes(get('find').toLowerCase().trim()),
  );
  if (get('sort') === 'Title') rows.sort((a, b) => a.tender.title.localeCompare(b.tender.title));
  else if (get('sort') === 'Highest value')
    rows.sort(
      (a, b) => Number(b.tender.estimated_value || 0) - Number(a.tender.estimated_value || 0),
    );
  else if (deadlines || get('sort') === 'Nearest deadline')
    rows.sort((a, b) => closing(a.tender) - closing(b.tender));
  const visible = rows.filter(
    (r) => !deadlines || !get('day') || istDay(closing(r.tender)) === get('day'),
  );
  function card(row: SavedItem | RecommendationItem) {
    const t = row.tender,
      root = '/tenders/' + t.id;
    const active = changes[t.id] ?? stored.has(t.id);
    const action = active
      ? 'Remove saved tender'
      : saved.hasNextPage && changes[t.id] === undefined
        ? 'Toggle saved status'
        : 'Save tender';
    return (
      <article key={t.id} className="pane opportunity">
        <div className="brief">
          <Artwork t={t} />
          <div className="min-w-0 flex-1">
            <small>{t.category || t.reference_number}</small>
            <h2>
              <Link href={root}>{t.title}</Link>
            </h2>
            <p>{t.organization || 'Buyer unavailable'}</p>
          </div>
          <Button
            iconOnly
            variant="ghost"
            title={action}
            aria-label={action + ' · ' + t.title}
            leadingIcon={active ? BookmarkCheck : Bookmark}
            disabled={!!busy || !saved.data}
            loading={busy === t.id}
            onClick={() => void toggle(t)}
          />
        </div>
        <Facts t={t} />
        {'saved_at' in row ? (
          <p>
            Saved {istDay(Date.parse(row.saved_at))} · {label(t.status ?? 'unknown')}{' '}
            {t.parent_reference && ' · Related to ' + t.parent_reference}
            <br />
            Eligibility · {label(row.eligibility)}　 Plan · {label(row.preparation)}
          </p>
        ) : (
          <div>
            <strong className="text-success">
              {label(row.kind)} · {Math.round(Number(row.relevance) * 100)}% relevance
            </strong>
            <p>{row.reasons[0] || 'No matching factors supplied.'}</p>
            <details>
              <summary>Match evidence &amp; gaps</summary>
              {row.reasons.slice(1).map((r) => (
                <p key={r}>{r}</p>
              ))}
              <p>
                {row.review_signals?.length
                  ? row.review_signals.map(label).join(' · ')
                  : 'Eligibility evidence not confirmed.'}
              </p>
              {row.documents?.map((d) => (
                <p key={d}>{d}</p>
              ))}
            </details>
          </div>
        )}
        <div className="desk-tools">
          <Link href={root} className={buttonClass()}>
            <ArrowUpRight size={15} />
            Details
          </Link>
          <Link href={root + '/eligibility'} className={buttonClass()}>
            <ShieldCheck size={15} />
            Eligibility
          </Link>
          <Link className={buttonClass('primary')} href={'/assistant?tender=' + t.id}>
            <FileSearch size={15} />
            Analyze
          </Link>
        </div>
      </article>
    );
  }
  return (
    <div className="grid min-w-0 gap-5">
      <header className="desk-title">
        <div>
          <h1>
            {rec
              ? 'Recommended opportunities for you'
              : deadlines
                ? 'Upcoming deadlines'
                : 'Saved tenders'}
          </h1>
          <p>
            {rec
              ? 'Matches based on your profile. Relevance is separate from eligibility.'
              : deadlines
                ? 'Saved opportunities grouped by the nearest closing window · IST'
                : 'Track deadlines, assessments and bid plans.'}
          </p>
        </div>
      </header>
      {deadlines && (
        <div className="metric-row">
          {buckets.slice(0, 4).map((b, i) => (
            <button
              key={b}
              className="pane desk-stat"
              aria-pressed={get('due') === b}
              onClick={() => change('due', get('due') === b ? '' : b)}
            >
              <CalendarClock />
              <span>
                <strong>
                  {saved.data ? savedRows.filter((r) => urgency(r.tender, now) === i).length : '—'}
                </strong>
                {b}
              </span>
            </button>
          ))}
        </div>
      )}
      <div className="desk-tools">
        <input
          className="control"
          type="search"
          aria-label="Search loaded tenders"
          value={get('find')}
          onChange={(e) => change('find', e.target.value)}
          placeholder="Search loaded tenders…"
        />
        {select('All categories', 'category', choices('category'))}
        {select('All sources', 'source', choices('source_name'))}
        {select('All deadlines', 'due', buckets)}
        {!deadlines && !rec && select('All statuses', 'status', choices('status'))}
        {select(rec ? 'Relevance' : deadlines ? 'Nearest deadline' : 'Recently saved', 'sort', [
          ...(deadlines ? [] : ['Nearest deadline']),
          'Highest value',
          'Title',
        ])}
        <Button
          leadingIcon={RotateCcw}
          onClick={() => window.history.replaceState(null, '', window.location.pathname)}
        >
          Reset
        </Button>
      </div>
      <div className="desk-tools">
        <span className="mr-auto">
          {result.data && visible.length + ' of ' + list.length + ' loaded'} {get('day')}
        </span>
        {deadlines && (
          <Link className="flex gap-2" href="/account/settings?tab=notifications">
            <Settings size={16} /> Reminders
          </Link>
        )}
        {(deadlines ? ['List', 'Calendar', 'Timeline'] : ['Grid', 'List']).map((view) => (
          <Button
            key={view}
            variant={layout === view ? 'primary' : 'secondary'}
            aria-pressed={layout === view}
            leadingIcon={
              view === 'Grid'
                ? LayoutGrid
                : view === 'Calendar'
                  ? CalendarDays
                  : view === 'Timeline'
                    ? GitBranch
                    : List
            }
            onClick={() => change('view', view)}
          >
            {view}
          </Button>
        ))}
      </div>
      {error && <ErrorState message={error} />}
      {saved.error && (
        <ErrorState message={saved.error.message} onRetry={() => void saved.refetch()} />
      )}
      {suggestions.error && (
        <ErrorState
          message={suggestions.error.message}
          onRetry={() => void suggestions.refetch()}
        />
      )}
      {result.isPending && <LoadingState label="Loading opportunities" layout={screen} />}
      {result.data && (
        <div className={deadlines && layout === 'Calendar' ? 'split-pane' : 'grid gap-4'}>
          {deadlines && layout === 'Calendar' && (
            <Calendar
              today={istDay(now)}
              day={get('day')}
              rows={rows.map((r) => r.tender)}
              onChange={(v) => change('day', v)}
            />
          )}
          {!visible.length ? (
            <div className="pane grid justify-items-start gap-4">
              <h2>{list.length ? 'No loaded tenders match this view.' : 'No tenders here yet.'}</h2>
              <Link className={buttonClass('primary')} href="/tenders">
                <Search size={16} />
                Explore tenders
              </Link>
            </div>
          ) : deadlines ? (
            <div className={'grid min-w-0 gap-5 ' + (layout === 'Timeline' ? 'time-track' : '')}>
              {buckets.map((b, i) => {
                const group = visible.filter((r) => urgency(r.tender, now) === i);
                return (
                  group.length > 0 && (
                    <section className="grid min-w-0 gap-3" key={b}>
                      <h2 className="flex gap-2 items-center font-semibold">
                        <i data-urgency={i} />
                        {b} · {group.length}
                      </h2>
                      {group.map((r) =>
                        layout === 'Timeline' ? (
                          <Link className="pane" key={r.tender.id} href={'/tenders/' + r.tender.id}>
                            {r.tender.title}
                            <Facts t={r.tender} />
                          </Link>
                        ) : (
                          card(r)
                        ),
                      )}
                    </section>
                  )
                );
              })}
            </div>
          ) : (
            <div className={layout === 'Grid' ? 'opportunities' : 'grid gap-4'}>
              {visible.map(card)}
            </div>
          )}
        </div>
      )}
      {result.hasNextPage && (
        <Button
          leadingIcon={Plus}
          loading={result.isFetchingNextPage}
          onClick={() => void result.fetchNextPage()}
        >
          Load more tenders
        </Button>
      )}
    </div>
  );
}
