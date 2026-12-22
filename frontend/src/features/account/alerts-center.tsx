'use client';

import Link from 'next/link';
import { type FormEvent, useEffect, useState } from 'react';
import { Bell, BellDot, Check, CheckCheck } from 'lucide-react';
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

export function NotificationCenter({ demo = false }: { demo?: boolean }) {
  const [rows, setRows] = useState<Notice[]>();
  const [error, setError] = useState('');
  const [marking, setMarking] = useState(false);
  useEffect(() => {
    let here = true;
    void accountRequest<Notice[]>('notifications')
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
  async function mark(id?: string) {
    setError('');
    setMarking(true);
    try {
      if (id) await accountRequest('notifications/' + id + '/read', 'POST');
      else await accountRequest('notifications/read', 'POST');
      setRows(await accountRequest<Notice[]>('notifications'));
    } catch {
      setError('Could not update notifications.');
    } finally {
      setMarking(false);
    }
  }
  return (
    <section className="space-y-4">
      <PageHeading
        className="glass workspace-welcome"
        title="Notification center"
        description="Track deadlines, matching notices, and tender changes."
        actions={
          rows?.some((notice) => !notice.read_at) && (
            <Button
              type="button"
              disabled={marking}
              leadingIcon={CheckCheck}
              onClick={() => void mark()}
            >
              Mark all as read
            </Button>
          )
        }
      />
      {error && <ErrorState message={error} />}
      {!rows && !error && <LoadingState label="Loading notifications…" />}
      {rows && !rows.length && (
        <p className="text-sm text-muted-foreground">
          Alerts for saved searches, deadlines, and changed tenders appear here.
        </p>
      )}
      <ul className="space-y-2">
        {rows?.map((notice) => (
          <li className="glass notification-row" data-unread={!notice.read_at} key={notice.id}>
            <div className="flex items-start gap-2">
              <span className="panel-icon">
                {notice.read_at ? (
                  <Bell size={16} aria-hidden="true" />
                ) : (
                  <BellDot size={16} aria-hidden="true" />
                )}
              </span>
              <div className="min-w-0">
                <p className="font-semibold">{notice.title}</p>
                <p className="text-sm text-muted-foreground">
                  <span className="capitalize">{notice.type.replaceAll('_', ' ')}</span> ·{' '}
                  <time dateTime={notice.created_at}>{relativeTime(notice.created_at)}</time>
                  {!notice.read_at && ' · Unread'}
                </p>
              </div>
            </div>
            <p>{notice.message}</p>
            {notice.href && (
              <Link
                className="text-primary underline"
                href={
                  demo && notice.href.startsWith('/tenders/')
                    ? '/development' + notice.href
                    : notice.href
                }
              >
                Open tender
              </Link>
            )}
            {!notice.read_at && (
              <Button
                type="button"
                disabled={marking}
                leadingIcon={Check}
                onClick={() => void mark(notice.id)}
              >
                Mark as read
              </Button>
            )}
          </li>
        ))}
      </ul>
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
        <Button type="submit">Save search</Button>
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
            >
              {search.enabled ? 'Disable' : 'Enable'}
            </Button>
            <Button
              type="button"
              onClick={() =>
                void accountRequest('saved-searches/' + search.id, 'DELETE').then(load)
              }
            >
              Delete
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}
