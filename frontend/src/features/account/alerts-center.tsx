'use client';

import {
  Save,
  Search,
  Trash2,
  Bell,
  Check,
  CheckCheck,
  Sparkles,
  CalendarClock,
  FileDiff,
  ClipboardCheck,
  ShieldCheck,
  Settings,
  ArrowRight,
  Plus,
} from 'lucide-react';
import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import { WorkspaceUser } from './avatar';
import { istDay } from './deadlines';
import { label } from './types';
import Link from 'next/link';
import { type FormEvent, useContext, useEffect, useState } from 'react';
import { PageHeading } from '@/components/ui/workspace';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { accountRequest } from './client';
import type { Notice, SavedSearch } from './workspace-home';

type SearchRecord = SavedSearch & { filters: { q?: string | null; state?: string | null } };

function relativeTime(value: string) {
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) return null;
  const minutes = Math.round((timestamp - Date.now()) / 60_000);
  const format = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
  if (Math.abs(minutes) < 60) return format.format(minutes, 'minute');
  if (Math.abs(minutes) < 1440) return format.format(Math.round(minutes / 60), 'hour');
  return format.format(Math.round(minutes / 1440), 'day');
}

const categoryIcons: Record<string, typeof Bell> = {
  deadline: CalendarClock,
  deadline_changed: CalendarClock,
  recommendation: Sparkles,
  corrigendum: FileDiff,
  preparation: ClipboardCheck,
  stale_assessment: ShieldCheck,
};
export function NotificationCenter({
  demo = false,
  compact = false,
}: {
  demo?: boolean;
  compact?: boolean;
}) {
  const user = useContext(WorkspaceUser);
  const cache = useQueryClient();
  const [filter, setFilter] = useState('All');
  const [category, setCategory] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const query = useInfiniteQuery({
    queryKey: ['notices', user?.id],
    initialPageParam: 0,
    gcTime: 0,
    retry: false,
    queryFn: ({ pageParam }) => accountRequest<Notice[]>('notifications?offset=' + pageParam),
    getNextPageParam: (page, _, offset) =>
      page.length === 20 && offset < 5000 ? offset + 20 : undefined,
  });
  const rows = query.data?.pages.flat() ?? [];
  const matches = rows.filter(
    (n) =>
      (filter === 'All' || (filter === 'Read') === !!n.read_at) &&
      (!category || category === n.type) &&
      (n.title + ' ' + n.message).toLowerCase().includes(text.trim().toLowerCase()),
  );
  async function mark(id?: string) {
    setBusy(true);
    setError('');
    try {
      await accountRequest(id ? 'notifications/' + id + '/read' : 'notifications/read', 'POST');
      window.dispatchEvent(new Event('alerts-changed'));
      await Promise.all([
        query.refetch(),
        cache.invalidateQueries({ queryKey: ['workspace', user?.id] }),
      ]);
    } catch {
      setError('Could not update notifications. Retry the action.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="grid gap-4 min-w-0">
      {!compact && (
        <PageHeading
          className="glass workspace-welcome"
          title="Notification center"
          description="Track deadlines, matching notices and tender changes."
        />
      )}
      <div className="desk-tools">
        {(compact ? ['All', 'Unread'] : ['All', 'Unread', 'Read']).map((v) => (
          <Button
            key={v}
            leadingIcon={v === 'Read' ? Check : Bell}
            aria-pressed={filter === v}
            variant={filter === v ? 'primary' : 'secondary'}
            onClick={() => setFilter(v)}
          >
            {v}
          </Button>
        ))}
        <Button disabled={busy} leadingIcon={CheckCheck} onClick={() => void mark()}>
          Mark all as read
        </Button>
        {!demo && (
          <Link
            className="flex items-center gap-2 text-primary"
            href="/account/settings?tab=notifications"
          >
            <Settings size={16} />
            Preferences
          </Link>
        )}
      </div>
      {!compact && (
        <div className="desk-tools">
          <input
            className="control"
            type="search"
            placeholder="Search loaded notifications"
            aria-label="Search notifications"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <select
            className="control"
            aria-label="Notification category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">All categories</option>
            {[...new Set(rows.map((n) => n.type))].map((v) => (
              <option key={v} value={v}>
                {label(v)}
              </option>
            ))}
          </select>
        </div>
      )}
      {query.isPending && <LoadingState label="Loading notifications…" />}
      {query.error && (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      )}
      {error && <ErrorState message={error} />}
      {query.data && !matches.length && <p>No matching alerts in the loaded notifications.</p>}
      {matches.map((n, i) => {
        const Icon = categoryIcons[n.type] ?? Bell;
        const day = istDay(Date.parse(n.created_at));
        return (
          <div key={n.id}>
            {(!i || istDay(Date.parse(matches[i - 1].created_at)) !== day) && (
              <h3 className="mb-2 text-sm text-muted-foreground">{day} · IST</h3>
            )}
            <article className="pane notification-row" data-unread={!n.read_at}>
              <strong className="flex items-center gap-2">
                <Icon className="shrink-0 text-primary" size={18} />
                {n.title}
              </strong>
              <small>
                {label(n.type)} · <time dateTime={n.created_at}>{relativeTime(n.created_at)}</time>
                {!n.read_at && ' · Unread'}
              </small>
              <p>{n.message}</p>
              <div className="desk-tools">
                {n.href && (
                  <Link
                    className="flex items-center gap-1 text-primary"
                    href={demo && n.href.startsWith('/tenders/') ? '/development' + n.href : n.href}
                  >
                    Open tender <ArrowRight size={16} />
                  </Link>
                )}
                {!n.read_at && (
                  <Button disabled={busy} leadingIcon={Check} onClick={() => void mark(n.id)}>
                    Mark as read
                  </Button>
                )}
              </div>
            </article>
          </div>
        );
      })}
      {query.hasNextPage && (
        <Button
          leadingIcon={Plus}
          loading={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
        >
          Load older notifications
        </Button>
      )}
      {compact && (
        <Link className="workspace-nav-link" href="/account/notifications">
          View all notifications <ArrowRight size={17} />
        </Link>
      )}
    </section>
  );
}
export function SavedSearches() {
  const [rows, setRows] = useState<SearchRecord[]>();
  const [error, setError] = useState('');
  async function load() {
    setRows(await accountRequest<SearchRecord[]>('saved-searches'));
  }
  useEffect(() => {
    let here = true;
    void accountRequest<SearchRecord[]>('saved-searches')
      .then((value) => {
        if (here) setRows(value);
      })
      .catch((reason: Error) => {
        if (here) setError(reason.message);
      });
    return () => {
      here = false;
    };
  }, []);
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    if (
      !['q', 'state', 'category', 'organization'].some((key) => String(form.get(key) ?? '').trim())
    ) {
      setError('Add a keyword, state, category or buyer organization.');
      return;
    }
    setError('');
    try {
      await accountRequest('saved-searches', 'POST', {
        name: form.get('name'),
        notify: form.get('notify') === 'on',
        filters: {
          q: form.get('q') || null,
          state: form.get('state') || null,
          category: form.get('category') || null,
          organization: form.get('organization') || null,
        },
      });
      formElement.reset();
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save the search.');
    }
  }
  return (
    <section className="space-y-4">
      <PageHeading
        className="glass workspace-welcome"
        title="Saved searches"
        description="Save tender filters and receive alerts when new notices match."
      />
      <form
        className="glass workspace-panel grid gap-3 sm:grid-cols-2"
        onSubmit={(event) => void create(event)}
      >
        <label>
          Name
          <input className="control block w-full" name="name" required maxLength={80} />
        </label>
        <label>
          Keyword
          <input className="control block w-full" name="q" maxLength={180} />
        </label>
        <label>
          State
          <input className="control block w-full" name="state" maxLength={120} />
        </label>
        <label>
          Category
          <input className="control block w-full" name="category" maxLength={180} />
        </label>
        <label>
          Buyer organization
          <input className="control block w-full" name="organization" maxLength={240} />
        </label>
        <label>
          <input name="notify" type="checkbox" defaultChecked /> Notify me in the app
        </label>
        <Button type="submit" leadingIcon={Save}>
          Save search
        </Button>
      </form>
      {error && <ErrorState message={error} />}
      {!rows && !error && <LoadingState label="Loading saved searches…" />}
      {rows && !rows.length && (
        <p className="text-sm text-muted-foreground">
          A saved search watches the public catalog. Add a keyword, state, category or buyer
          organization.
        </p>
      )}
      <ul className="space-y-2">
        {rows?.map((search) => (
          <li className="surface flex flex-wrap items-center gap-3 p-4" key={search.id}>
            <span>
              {search.name}
              {!search.enabled && ' · Disabled'}
            </span>
            <Button
              type="button"
              onClick={() =>
                void accountRequest('saved-searches/' + search.id, 'PATCH', {
                  enabled: !search.enabled,
                }).then(load)
              }
              leadingIcon={Search}
            >
              {search.enabled ? 'Disable' : 'Enable'}
            </Button>
            <Button
              type="button"
              onClick={() =>
                void accountRequest('saved-searches/' + search.id, 'DELETE').then(load)
              }
              leadingIcon={Trash2}
            >
              Delete
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
