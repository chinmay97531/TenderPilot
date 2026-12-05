'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { AccountError, accountRequest } from './client';
import { accountNames, accountTypes, type UserAccount } from './types';
import { NotificationCenter, SavedSearches } from './alerts-center';
import { Onboarding } from './onboarding';
import { WorkspaceHome, type DashboardData } from './workspace-home';

const authTitles: Record<string, string> = {
  login: 'Sign in',
  register: 'Create an account',
  verify: 'Verify email',
  forgot: 'Request a password reset',
  reset: 'Reset password',
};
type Session = { id: string; created_at: string; expires_at: string };

function AuthForm({
  screen,
  next,
  demo,
  googleFailed,
}: {
  screen: string;
  next: string;
  demo: boolean;
  googleFailed: boolean;
}) {
  const router = useRouter();
  const [passwordVisible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState(false);
  const [googleAvailable, setGoogleAvailable] = useState(false);
  useEffect(() => {
    if (demo || !['login', 'register'].includes(screen)) return;
    let active = true;
    void accountRequest<{ available: boolean }>('auth/google/status', 'GET', undefined, false)
      .then(({ available }) => {
        if (active) setGoogleAvailable(available);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [demo, screen]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError('');
    setMessage('');
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const action =
      { forgot: 'forgot-password', reset: 'reset-password', verify: 'verify-email' }[screen] ??
      screen;
    try {
      await accountRequest('auth/' + action, 'POST', data, false);
      if (screen === 'login') router.replace(next);
      else if (screen === 'register')
        router.replace('/account/login?next=' + encodeURIComponent(next));
      else
        setMessage(
          screen === 'forgot'
            ? 'If this account exists, the request was accepted. Use your configured delivery channel.'
            : screen === 'verify'
              ? 'Email verified. You can return to your account.'
              : 'Password updated. Sign in again.',
        );
    } catch (problem) {
      const message =
        problem instanceof AccountError && screen === 'register' && problem.status === 403
          ? 'Self-service registration is unavailable. Use an account provided by the operator.'
          : problem instanceof AccountError && screen === 'forgot' && problem.status === 503
            ? 'Reset email is unavailable. Contact the operator for account access.'
            : problem instanceof Error
              ? problem.message
              : 'The request failed.';
      setError(message);
    } finally {
      setPending(false);
    }
  }
  const email = ['login', 'register', 'forgot'].includes(screen);
  const password = ['login', 'register', 'reset'].includes(screen);
  return (
    <section className="glass mx-auto max-w-lg space-y-5 p-6 sm:p-8">
      <h1 className="text-3xl font-semibold">
        {demo ? 'Synthetic bidder sign-in' : authTitles[screen]}
      </h1>
      {demo && <p>Use the supplied bidder credentials. Do not enter a personal account.</p>}
      <form className="space-y-4" onSubmit={submit}>
        {screen === 'register' && (
          <>
            <label className="block">
              Full name
              <input
                className="control block w-full"
                name="full_name"
                required
                maxLength={120}
                autoComplete="name"
              />
            </label>
            <label className="block">
              Account type
              <select className="control block w-full" name="account_type">
                {accountTypes.map((type) => (
                  <option value={type} key={type}>
                    {accountNames[type]}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        {email && (
          <label className="block">
            Email
            <input
              className="control block w-full"
              name="email"
              type="email"
              required
              autoComplete="email"
            />
          </label>
        )}
        {['reset', 'verify'].includes(screen) && (
          <label className="block">
            Verification code
            <input
              className="control block w-full"
              name="token"
              required
              autoComplete="one-time-code"
            />
          </label>
        )}
        {password && (
          <>
            <label className="block">
              Password
              <input
                className="control block w-full"
                name="password"
                type={passwordVisible ? 'text' : 'password'}
                required
                minLength={screen === 'login' ? 1 : 12}
                maxLength={128}
                autoComplete={screen === 'login' ? 'current-password' : 'new-password'}
              />
            </label>
            <Button
              type="button"
              variant="ghost"
              aria-pressed={passwordVisible}
              onClick={() => setVisible(!passwordVisible)}
            >
              {passwordVisible ? 'Hide password' : 'Show password'}
            </Button>
          </>
        )}
        {error && <ErrorState message={error} />}
        {message && <p role="status">{message}</p>}
        <Button type="submit" disabled={pending}>
          {pending ? 'Working…' : authTitles[screen]}
        </Button>
      </form>
      {googleFailed && (
        <p role="alert">
          Google sign-in did not complete. Try again or sign in with your existing account.
        </p>
      )}
      {googleAvailable && (
        <a
          className="control inline-flex"
          href={'/api/workspace/auth/google/start?next=' + encodeURIComponent(next)}
        >
          Continue with Google
        </a>
      )}
      {!demo && (
        <nav className="flex flex-wrap gap-4 text-sm text-primary" aria-label="Account options">
          {screen !== 'login' && (
            <Link href={'/account/login?next=' + encodeURIComponent(next)}>Sign in</Link>
          )}
          {screen !== 'register' && (
            <Link href={'/account/register?next=' + encodeURIComponent(next)}>
              Create an account
            </Link>
          )}
          <Link href="/account/forgot">Forgot password</Link>
          <Link href="/account/reset">Enter reset code</Link>
          <Link href="/account/verify">Verify email</Link>
        </nav>
      )}
    </section>
  );
}

function Settings({ user }: { user: UserAccount }) {
  const router = useRouter();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  const [canLink, setCanLink] = useState(false);
  async function load() {
    await accountRequest<Session[]>('auth/sessions')
      .then(setSessions)
      .catch((e: Error) => setError(e.message));
  }
  useEffect(() => {
    void load();
    void accountRequest<{ available: boolean }>('auth/google/status', 'GET', undefined, false)
      .then((result) => setCanLink(result.available))
      .catch(() => undefined);
  }, []);
  async function linkGoogle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError('');
    try {
      const result = await accountRequest<{ authorization_url: string }>(
        'auth/google/link',
        'POST',
        input,
      );
      if (!result.authorization_url.startsWith('https://accounts.google.com/o/oauth2/v2/auth?'))
        throw new Error('Google sign-in is unavailable.');
      window.location.assign(result.authorization_url);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not link Google.');
      setPending(false);
    }
  }
  async function action(path: string, method: string, data?: object, leave = false) {
    setPending(true);
    setError('');
    setNotice('');
    try {
      await accountRequest(path, method, data);
      if (leave) router.replace('/account/login');
      else {
        setNotice('Account updated.');
        void load();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The account request failed.');
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-semibold">Account settings</h1>
      <p>
        {user.email} · {user.verified_at ? 'Verified' : 'Email verification pending'}
      </p>
      {error && <ErrorState message={error} />}
      {notice && <p role="status">{notice}</p>}
      <div className="flex flex-wrap gap-3">
        <Button
          disabled={pending}
          onClick={() => void action('auth/logout', 'POST', undefined, true)}
        >
          Sign out
        </Button>
        {!user.verified_at && (
          <>
            <Button
              disabled={pending}
              onClick={() => void action('auth/resend-verification', 'POST', { email: user.email })}
            >
              Request verification code
            </Button>
            <Link className="self-center text-primary" href="/account/verify">
              Enter verification code
            </Link>
          </>
        )}
      </div>
      {user.google_linked ? (
        <p>Google sign-in is linked to this account.</p>
      ) : (
        canLink && (
          <form className="surface space-y-3 p-4" onSubmit={(event) => void linkGoogle(event)}>
            <h2 className="text-xl font-semibold">Link Google sign-in</h2>
            <label className="block">
              Current password
              <input
                className="control block"
                type="password"
                name="current_password"
                required
                autoComplete="current-password"
              />
            </label>
            <Button type="submit" disabled={pending}>
              Link Google
            </Button>
          </form>
        )
      )}
      <section className="surface space-y-3 p-4">
        <h2 className="text-xl font-semibold">Active sessions</h2>
        {sessions.map((session) => (
          <div key={session.id} className="flex flex-wrap items-center gap-2">
            <p>Signed in {new Date(session.created_at).toLocaleString()}</p>
            <Button
              disabled={pending}
              onClick={() => void action('auth/sessions/' + session.id, 'DELETE')}
            >
              Revoke session
            </Button>
          </div>
        ))}
      </section>
      <form
        className="surface space-y-3 p-4"
        onSubmit={(event) => {
          event.preventDefault();
          void action(
            'auth/change-password',
            'POST',
            Object.fromEntries(new FormData(event.currentTarget)),
            true,
          );
        }}
      >
        <h2 className="text-xl font-semibold">Change password</h2>
        <label className="block">
          Current password
          <input
            className="control block"
            type="password"
            name="current_password"
            required
            autoComplete="current-password"
          />
        </label>
        <label className="block">
          New password
          <input
            className="control block"
            type="password"
            name="password"
            minLength={12}
            required
            autoComplete="new-password"
          />
        </label>
        <Button type="submit" disabled={pending}>
          Change password and sign out
        </Button>
      </form>
      <section className="surface space-y-3 p-4">
        <h2 className="text-xl font-semibold">Delete stored data</h2>
        <p className="text-sm">
          Deleting your business profile removes its assessments and checklist progress. Deleting
          your account also revokes its sessions and removes saved tenders.
        </p>
        <Button
          disabled={pending}
          onClick={() => {
            if (window.confirm('Delete your business profile, assessments and checklists?'))
              void action('business-profile', 'DELETE');
          }}
        >
          Delete business profile
        </Button>
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (window.confirm('Permanently delete your account and account data?'))
              void action(
                'auth/me',
                'DELETE',
                Object.fromEntries(new FormData(event.currentTarget)),
                true,
              );
          }}
        >
          <label className="block">
            Confirm password to delete your account
            <input
              className="control block"
              type="password"
              name="current_password"
              required
              autoComplete="current-password"
            />
          </label>
          <Button type="submit" disabled={pending}>
            Delete account
          </Button>
        </form>
      </section>
    </div>
  );
}

function Dashboard({ user, demo }: { user: UserAccount; demo: boolean }) {
  const [data, setData] = useState<DashboardData>();
  const [error, setError] = useState('');
  useEffect(() => {
    let here = true;
    void accountRequest<DashboardData>('account-dashboard')
      .then((value) => {
        if (here) setData(value);
      })
      .catch((e: Error) => {
        if (here) setError(e.message);
      });
    return () => {
      here = false;
    };
  }, []);
  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-semibold">Your tender workspace</h1>
      <p>Signed in as {user.full_name}</p>
      {error && <ErrorState message={error} />}
      {!data && !error && <LoadingState label="Loading workspace…" />}
      {data && <WorkspaceHome data={data} demo={demo} />}
    </div>
  );
}

function PrivateAccount({ screen, demo }: { screen: string; demo: boolean }) {
  const router = useRouter();
  const [user, setUser] = useState<UserAccount>();
  const [error, setError] = useState('');
  useEffect(() => {
    let here = true;
    void accountRequest<UserAccount>('auth/me')
      .then((value) => {
        if (here) setUser(value);
      })
      .catch((e: Error) => {
        if (!here) return;
        if (e instanceof AccountError && e.status === 401) router.replace('/account/login');
        else setError(e.message);
      });
    return () => {
      here = false;
    };
  }, [router]);
  if (error) return <ErrorState message={error} />;
  if (!user) return <LoadingState label="Checking your session…" />;
  return (
    <>
      <nav aria-label="Workspace navigation" className="mb-5 flex flex-wrap gap-4 text-primary">
        <Link href="/account/dashboard">Dashboard</Link>
        <Link href="/account/searches">Saved searches</Link>
        <Link href="/account/notifications">Notifications</Link>
        <Link href="/account/onboarding">Business profile</Link>
        {demo ? (
          <button
            type="button"
            className="underline"
            onClick={() => {
              void accountRequest('auth/logout', 'POST')
                .then(() => router.replace('/account/login'))
                .catch((e: Error) => setError(e.message));
            }}
          >
            Sign out
          </button>
        ) : (
          <Link href="/account/settings">Account settings</Link>
        )}
      </nav>
      {screen === 'settings' ? (
        <Settings user={user} />
      ) : screen === 'onboarding' ? (
        <Onboarding account={user} />
      ) : screen === 'notifications' ? (
        <NotificationCenter demo={demo} />
      ) : screen === 'searches' ? (
        <SavedSearches />
      ) : (
        <Dashboard user={user} demo={demo} />
      )}
    </>
  );
}

export function AccountPages({
  googleFailed = false,
  screen,
  next,
  demo = false,
}: {
  googleFailed?: boolean;
  screen: string;
  next: string;
  demo?: boolean;
}) {
  return screen in authTitles ? (
    <AuthForm screen={screen} next={next} demo={demo} googleFailed={googleFailed} />
  ) : (
    <PrivateAccount screen={screen} demo={demo} />
  );
}
