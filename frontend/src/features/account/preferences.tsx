'use client';
import { RefreshCw, Save, Sun, Moon, Monitor, Undo2 } from 'lucide-react';
import { useTheme } from 'next-themes';
import { useState, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { LoadingState } from '@/components/ui/loading-state';
import { ErrorState } from '@/components/ui/error-state';
import { accountRequest } from './client';
import { label, type UserAccount } from './types';

export function useUnsaved(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    function unload(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    function leave(e: MouseEvent) {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.button !== 0) return;
      const link = e.target instanceof Element ? e.target.closest('a') : null;
      if (link && link.target !== '_blank' && !window.confirm('Discard unsaved changes?')) {
        e.preventDefault();
        e.stopPropagation();
      }
    }
    window.addEventListener('beforeunload', unload);
    document.addEventListener('click', leave, true);
    return () => {
      window.removeEventListener('beforeunload', unload);
      document.removeEventListener('click', leave, true);
    };
  }, [dirty]);
}
export function Appearance() {
  const { theme, setTheme } = useTheme();
  const [reduce, setReduce] = useState(
    () => typeof document !== 'undefined' && document.documentElement.dataset.motion === 'reduce',
  );
  return (
    <section className="pane grid gap-4">
      <h2>Appearance</h2>
      <div className="grid gap-3 sm:grid-cols-3">
        {(
          [
            [Sun, 'light'],
            [Moon, 'dark'],
            [Monitor, 'system'],
          ] as const
        ).map(([Icon, v]) => (
          <button
            key={v}
            className="preview-mode"
            aria-pressed={theme === v}
            onClick={() => setTheme(v)}
          >
            <span data-scheme={v}>
              <Icon />
            </span>
            {label(v)}
          </button>
        ))}
      </div>
      <label>
        <input
          type="checkbox"
          checked={reduce}
          onChange={(e) => {
            const value = e.target.checked ? 'reduce' : 'auto';
            document.documentElement.dataset.motion = value;
            setReduce(e.target.checked);
            try {
              localStorage.setItem('motion', value);
            } catch {
              /* Continue in this tab. */
            }
          }}
        />{' '}
        Reduce motion on this device
      </label>
      <p>System motion restrictions always apply.</p>
    </section>
  );
}

type Pref = { reminder_days: number[]; enabled_types: string[] };
const kinds = [
  'saved_search',
  'recommendation',
  'deadline',
  'deadline_changed',
  'corrigendum',
  'stale_assessment',
  'preparation',
  'closed',
];
function PreferenceForm({ initial }: { initial: Pref }) {
  const [base, setBase] = useState(initial);
  const [days, setDays] = useState(initial.reminder_days.join(', '));
  const [types, setTypes] = useState(initial.enabled_types);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const dirty =
    days !== base.reminder_days.join(', ') || types.join() !== base.enabled_types.join();
  useUnsaved(dirty);
  function reset(p: Pref) {
    setDays(p.reminder_days.join(', '));
    setTypes(p.enabled_types);
    setError('');
    setNotice('');
  }
  return (
    <form
      className="pane grid gap-4"
      onSubmit={async (e) => {
        e.preventDefault();
        const values = days.split(',').map(Number);
        if (
          values.length > 5 ||
          values.some((n) => !Number.isInteger(n) || n < 1 || n > 30) ||
          new Set(values).size !== values.length
        ) {
          setError('Choose one to five different days from 1 to 30.');
          return;
        }
        setBusy(true);
        try {
          const saved = await accountRequest<Pref>('notification-preferences', 'PUT', {
            enabled_types: types,
            reminder_days: values,
          });
          reset(saved);
          setBase(saved);
          setNotice('Notification preferences saved.');
        } catch {
          setError('Preferences could not be saved. Retry your changes.');
        } finally {
          setBusy(false);
        }
      }}
    >
      <h2>In-app notifications</h2>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
        {kinds.map((v) => (
          <label className="flex gap-2 items-center" key={v}>
            <input
              className="size-5 accent-indigo-600"
              type="checkbox"
              checked={types.includes(v)}
              onChange={(e) =>
                setTypes(e.target.checked ? [...types, v] : types.filter((t) => t !== v))
              }
            />
            {label(v)}
          </label>
        ))}
      </fieldset>
      <label>
        Reminder days before closing, separated by commas
        <input
          className="control mt-2 block w-full"
          required
          disabled={busy}
          value={days}
          onChange={(e) => setDays(e.target.value)}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      {!dirty && notice && <p role="status">{notice}</p>}
      <div className="desk-tools">
        <Button leadingIcon={Save} variant="primary" type="submit" loading={busy} disabled={!dirty}>
          Save preferences
        </Button>
        <Button leadingIcon={Undo2} disabled={busy || !dirty} onClick={() => reset(base)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
export function Preferences({ id }: { id: string }) {
  const result = useQuery({
    queryKey: ['preferences', id],
    queryFn: () => accountRequest<Pref>('notification-preferences'),
    retry: false,
    gcTime: 0,
  });
  return result.data ? (
    <PreferenceForm initial={result.data} />
  ) : result.error ? (
    <ErrorState message={result.error.message} onRetry={() => void result.refetch()} />
  ) : (
    <LoadingState label="Loading preferences" />
  );
}
export function AccountName({ user }: { user: UserAccount }) {
  const [name, setName] = useState(user.full_name);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  useUnsaved(name !== user.full_name && status !== 'saved');
  return (
    <form
      className="pane grid gap-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          await accountRequest('auth/me', 'PATCH', { full_name: name.trim() });
          setStatus('saved');
        } catch {
          setStatus('Unable to update name. Check the entered name.');
          setBusy(false);
        }
      }}
    >
      <label>
        Name
        <input
          value={name}
          disabled={busy}
          required
          maxLength={100}
          pattern=".*\S.*"
          className="control block w-full"
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <p>{user.email}</p>
      <div className="desk-tools">
        <Button
          disabled={busy || name === user.full_name}
          leadingIcon={Save}
          variant="primary"
          type="submit"
        >
          Save name
        </Button>
        <Button disabled={busy} leadingIcon={Undo2} onClick={() => setName(user.full_name)}>
          Cancel
        </Button>
      </div>
      {status === 'saved' ? (
        <p role="status">
          Name saved.{' '}
          <button type="button" onClick={() => location.reload()}>
            <RefreshCw size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Refresh workspace
          </button>
        </p>
      ) : (
        status && <p role="alert">{status}</p>
      )}
    </form>
  );
}
