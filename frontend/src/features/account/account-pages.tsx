'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { AccountError, accountRequest } from './client';
import {
  accountNames,
  accountTypes,
  label,
  type AssessmentSummary,
  type ProfileView,
  type Tender,
  type UserAccount,
} from './types';
import { Onboarding } from './onboarding';

const authTitles: Record<string, string> = {
  login: 'Sign in',
  register: 'Create an account',
  verify: 'Verify email',
  forgot: 'Request a password reset',
  reset: 'Reset password',
};
type Session = { id: string; created_at: string; expires_at: string };
type DashboardData = {
  profile: ProfileView;
  saved: Tender[];
  upcoming: Tender[];
  assessments: AssessmentSummary[];
  recommendations: { tender: Tender; kind: string; reasons: string[] }[];
};

function AuthForm({ screen, next }: { screen: string; next: string }) {
  const router = useRouter();
  const [passwordVisible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [pending, setPending] = useState(false);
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
      setError(problem instanceof Error ? problem.message : 'The request failed.');
    } finally {
      setPending(false);
    }
  }
  const email = ['login', 'register', 'forgot'].includes(screen);
  const password = ['login', 'register', 'reset'].includes(screen);
  return (
    <section className="glass mx-auto max-w-lg space-y-5 p-6 sm:p-8">
      <h1 className="text-3xl font-semibold">{authTitles[screen]}</h1>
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
      <nav className="flex flex-wrap gap-4 text-sm text-primary" aria-label="Account options">
        {screen !== 'login' && (
          <Link href={'/account/login?next=' + encodeURIComponent(next)}>Sign in</Link>
        )}
        {screen !== 'register' && (
          <Link href={'/account/register?next=' + encodeURIComponent(next)}>Create an account</Link>
        )}
        <Link href="/account/forgot">Forgot password</Link>
        <Link href="/account/reset">Enter reset code</Link>
        <Link href="/account/verify">Verify email</Link>
      </nav>
    </section>
  );
}

function Settings({ user }: { user: UserAccount }) {
  const router = useRouter();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  async function load() {
    await accountRequest<Session[]>('auth/sessions')
      .then(setSessions)
      .catch((e: Error) => setError(e.message));
  }
  useEffect(() => {
    void load();
  }, []);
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

function TenderLinks({ entries, empty }: { entries: Tender[]; empty: string }) {
  if (!entries.length) return <p className="text-sm text-muted-foreground">{empty}</p>;
  return (
    <ul className="grid gap-2">
      {entries.map((tender) => (
        <li key={tender.id}>
          <Link className="text-primary hover:underline" href={'/tenders/' + tender.id}>
            {tender.title}
          </Link>
          {tender.closes_at && (
            <p className="text-sm text-muted-foreground">
              Closes {new Date(tender.closes_at).toLocaleDateString()}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

function Dashboard({ user }: { user: UserAccount }) {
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
      {data && (
        <div className="grid gap-4 md:grid-cols-2">
          <section className="glass space-y-2 p-5">
            <h2 className="text-xl font-semibold">Business profile</h2>
            <p>
              {data.profile.complete_sections.length} of {data.profile.available_sections} sections
              contain information.
            </p>
            <Link className="text-primary underline" href="/account/onboarding">
              {data.profile.data.completed ? 'Edit profile' : 'Continue onboarding'}
            </Link>
          </section>
          <section className="surface space-y-2 p-5">
            <h2 className="text-xl font-semibold">Saved tenders</h2>
            <TenderLinks entries={data.saved} empty="No public tenders saved." />
          </section>
          <section className="surface space-y-2 p-5">
            <h2 className="text-xl font-semibold">Upcoming deadlines</h2>
            <TenderLinks
              entries={data.upcoming}
              empty="No upcoming deadlines from your saved tenders."
            />
          </section>
          <section className="surface space-y-2 p-5">
            <h2 className="text-xl font-semibold">Relevant opportunities</h2>
            {!data.recommendations.length && (
              <p className="text-sm text-muted-foreground">
                No matching public opportunities are available for your declared preferences.
              </p>
            )}
            <ul>
              {data.recommendations.map(({ tender, kind, reasons }) => (
                <li className="mb-2" key={tender.id}>
                  <Link href={'/tenders/' + tender.id} className="text-primary">
                    {tender.title}
                  </Link>
                  <p className="text-sm">
                    {label(kind)} · {reasons.join(' ')}
                  </p>
                </li>
              ))}
            </ul>
          </section>
          <section className="surface space-y-2 p-5 md:col-span-2">
            <h2 className="text-xl font-semibold">Recent assessments</h2>
            {!data.assessments.length && (
              <p className="text-sm text-muted-foreground">
                No recent assessments with current public evidence.
              </p>
            )}
            {data.assessments.map((item) => (
              <article
                className="border-b border-border py-2 last:border-0"
                key={item.assessment_id}
              >
                <Link
                  className="text-primary"
                  href={
                    '/tenders/' + item.tender_id + '/eligibility?assessment=' + item.assessment_id
                  }
                >
                  {item.tender_title}
                </Link>
                <p className="text-sm">
                  {item.stale ? 'Stale · ' : ''}
                  {label(item.overall)} · {item.gaps} gaps · {item.ready_documents} of{' '}
                  {item.required_documents} documents ready
                </p>
              </article>
            ))}
          </section>
        </div>
      )}
    </div>
  );
}

function PrivateAccount({ screen }: { screen: string }) {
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
        <Link href="/account/onboarding">Business profile</Link>
        <Link href="/account/settings">Account settings</Link>
      </nav>
      {screen === 'settings' ? (
        <Settings user={user} />
      ) : screen === 'onboarding' ? (
        <Onboarding account={user} />
      ) : (
        <Dashboard user={user} />
      )}
    </>
  );
}

export function AccountPages({ screen, next }: { screen: string; next: string }) {
  return screen in authTitles ? (
    <AuthForm screen={screen} next={next} />
  ) : (
    <PrivateAccount screen={screen} />
  );
}
