'use client';

import {
  Send,
  LogIn,
  Trash2,
  LogOut,
  BellRing,
  SunMoon,
  LockKeyhole,
  Building2,
  Compass,
  Eye,
  EyeOff,
  KeyRound,
  Pencil,
  ShieldCheck,
  UserPlus,
  UserRound,
} from 'lucide-react';
import Link from 'next/link';
import { useSearchParams, usePathname, useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useState } from 'react';
import { Appearance, AccountName, Preferences } from './preferences';
import { useExit } from './header-menus';
import { Desk } from './desk';
import { Button, buttonClass } from '@/components/ui/button';
import { PanelHeading, PageHeading } from '@/components/ui/workspace';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { AccountError, accountRequest } from './client';
import { authPaths, signInPath } from './routes';
import { AvatarEditor } from './avatar-editor';

import { ContinueSession } from './continue-session';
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
  const returnQuery = '?next=' + encodeURIComponent(next);
  const continuePath = '/account/continue' + returnQuery;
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
      if (screen === 'login') router.replace(demo ? next : continuePath);
      else if (screen === 'register') router.replace(authPaths.login + returnQuery);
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
    <section className={demo ? 'glass mx-auto max-w-lg space-y-5 p-6 sm:p-8' : 'auth-card glass'}>
      <header className="auth-card-heading">
        {!demo && (
          <span className="auth-card-icon">
            <ShieldCheck size={22} aria-hidden="true" />
          </span>
        )}
        <h1>
          {demo
            ? 'Synthetic bidder sign-in'
            : screen === 'login'
              ? 'Welcome back'
              : authTitles[screen]}
        </h1>
        <p>
          {demo
            ? 'Use the supplied bidder credentials.'
            : {
                login: 'Sign in to your TenderPilot workspace.',
                register: 'Create your workspace for tender discovery and bid preparation.',
                forgot: 'Enter the email address associated with your account.',
                reset: 'Enter your reset code and choose a new password.',
                verify: 'Enter the verification code sent to your email address.',
              }[screen]}
        </p>
      </header>
      {googleFailed && (
        <ErrorState message="Google sign-in did not complete. Try again or sign in with email." />
      )}
      {googleAvailable && (
        <>
          <a
            className="auth-google"
            href={'/api/workspace/auth/google/start?next=' + encodeURIComponent(continuePath)}
          >
            <span className="auth-google-mark" aria-hidden="true">
              G
            </span>
            Continue with Google
          </a>
          <p className="auth-divider">or continue with email</p>
        </>
      )}
      <form className="auth-form" onSubmit={submit}>
        {screen === 'register' && (
          <>
            <label className="auth-field">
              Full name
              <input
                className="control"
                name="full_name"
                required
                maxLength={120}
                autoComplete="name"
              />
            </label>
            <label className="auth-field">
              Account type
              <select className="control" name="account_type">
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
          <label className="auth-field">
            Email address
            <input
              className="control"
              name="email"
              type="email"
              required
              autoComplete="email"
              placeholder="you@company.com"
            />
          </label>
        )}
        {['reset', 'verify'].includes(screen) && (
          <label className="auth-field">
            Verification code
            <input className="control" name="token" required autoComplete="one-time-code" />
          </label>
        )}
        {password && (
          <div className="auth-field">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="auth-password">Password</label>
              {!demo && screen === 'login' && <Link href={authPaths.forgot}>Forgot password?</Link>}
            </div>
            <div className="auth-password">
              <input
                id="auth-password"
                className="control"
                name="password"
                type={passwordVisible ? 'text' : 'password'}
                required
                minLength={screen === 'login' ? 1 : 12}
                maxLength={128}
                autoComplete={screen === 'login' ? 'current-password' : 'new-password'}
              />
              <button
                type="button"
                className="auth-reveal"
                aria-label={passwordVisible ? 'Hide password' : 'Show password'}
                aria-pressed={passwordVisible}
                onClick={() => setVisible(!passwordVisible)}
              >
                {passwordVisible ? (
                  <EyeOff size={19} aria-hidden="true" />
                ) : (
                  <Eye size={19} aria-hidden="true" />
                )}
              </button>
            </div>
          </div>
        )}
        {error && <ErrorState message={error} />}
        {message && (
          <p className="text-sm" role="status">
            {message}
          </p>
        )}
        <Button
          className="auth-submit"
          type="submit"
          loading={pending}
          leadingIcon={screen === 'login' ? LogIn : screen === 'register' ? UserPlus : KeyRound}
        >
          {pending ? 'Working…' : authTitles[screen]}
        </Button>
      </form>
      {!demo && (
        <nav className="auth-links" aria-label="Account options">
          {screen === 'login' ? (
            <p>
              New to TenderPilot?{' '}
              <Link href={authPaths.register + returnQuery}>Create an account</Link>
            </p>
          ) : (
            <Link href={authPaths.login + returnQuery}>Back to sign in</Link>
          )}
          {screen === 'forgot' && <Link href={authPaths.reset}>I have a reset code</Link>}
        </nav>
      )}
    </section>
  );
}

function Settings({ user, googleAvatar }: { user: UserAccount; googleAvatar?: string }) {
  const exit = useExit();
  const tabs = [
    ['account', 'Account', UserRound],
    ['appearance', 'Appearance', SunMoon],
    ['notifications', 'Notifications', BellRing],
    ['preferences', 'Procurement preferences', Building2],
    ['security', 'Security', ShieldCheck],
    ['privacy', 'Privacy and data', LockKeyhole],
  ] as const;
  const selected = useSearchParams().get('tab');
  const tab = tabs.find(([id]) => id === selected)?.[0] ?? 'account';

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
      if (leave) exit();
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
      <PageHeading
        className="glass workspace-welcome"
        title="Account settings"
        description={
          <>
            {user.email} · {user.verified_at ? 'Verified' : 'Email verification pending'}
          </>
        }
      />
      <div className="split-pane">
        <nav className="pane grid gap-1" aria-label="Settings categories">
          {tabs.map(([id, title, Icon]) => (
            <Link
              key={id}
              href={'/account/settings?tab=' + id}
              className="workspace-nav-link"
              aria-current={tab === id ? 'page' : undefined}
            >
              <Icon size={17} />
              {title}
            </Link>
          ))}
        </nav>
        <div className="min-w-0 grid gap-4">
          {tab === 'appearance' && <Appearance />}
          {tab === 'notifications' && <Preferences id={user.id} />}
          {error && <ErrorState message={error} />}
          {notice && <p role="status">{notice}</p>}
          {tab === 'account' && (
            <>
              <AccountName user={user} />
              <AvatarEditor user={user} googleResult={googleAvatar} />
            </>
          )}
          {(tab === 'security' || tab === 'account') && (
            <div className="flex flex-wrap gap-3">
              <Button
                leadingIcon={LogOut}
                disabled={pending}
                onClick={() => void action('auth/logout', 'POST', undefined, true)}
              >
                Sign out
              </Button>
              {!user.verified_at && (
                <>
                  <Button
                    disabled={pending}
                    onClick={() =>
                      void action('auth/resend-verification', 'POST', { email: user.email })
                    }
                    leadingIcon={Send}
                  >
                    Request verification code
                  </Button>
                  <Link className="self-center text-primary" href="/account/verify">
                    Enter verification code
                  </Link>
                </>
              )}
            </div>
          )}
          {tab === 'security' && (
            <>
              {user.google_linked ? (
                <p>Google sign-in is linked to this account.</p>
              ) : (
                canLink && (
                  <form
                    className="glass workspace-panel space-y-3"
                    onSubmit={(event) => void linkGoogle(event)}
                  >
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
                    <Button type="submit" disabled={pending} leadingIcon={LogIn}>
                      Link Google
                    </Button>
                  </form>
                )
              )}
            </>
          )}
          {tab === 'preferences' && (
            <>
              <section className="glass workspace-panel">
                <PanelHeading title="Business profile" icon={UserRound} />
                <Link className="text-primary underline" href="/account/onboarding">
                  <Pencil size={16} aria-hidden="true" className="mr-1 inline" /> Edit profile and
                  tender preferences
                </Link>
              </section>
            </>
          )}
          {tab === 'notifications' && (
            <section className="glass workspace-panel">
              <PanelHeading title="Notifications" icon={BellRing} />
              <Link className="text-primary underline" href="/account/searches">
                Manage saved searches and alerts
              </Link>
            </section>
          )}
          {tab === 'security' && (
            <>
              <section className="glass workspace-panel space-y-3">
                <PanelHeading title="Active sessions" icon={ShieldCheck} />
                {sessions.map((session) => (
                  <div key={session.id} className="flex flex-wrap items-center gap-2">
                    <p>Signed in {new Date(session.created_at).toLocaleString()}</p>
                    <Button
                      disabled={pending}
                      onClick={() => {
                        if (confirm('Revoke this session?'))
                          void action('auth/sessions/' + session.id, 'DELETE');
                      }}
                      leadingIcon={Trash2}
                    >
                      Revoke session
                    </Button>
                  </div>
                ))}
              </section>
              <form
                className="glass workspace-panel space-y-3"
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
                <PanelHeading title="Change password" icon={KeyRound} />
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
                <Button type="submit" disabled={pending} leadingIcon={LogOut}>
                  Change password and sign out
                </Button>
              </form>
            </>
          )}
          {tab === 'privacy' && (
            <section className="glass workspace-panel space-y-3">
              <h2 className="text-xl font-semibold">Delete stored data</h2>
              <p className="text-sm">
                Deleting your business profile removes its assessments and checklist progress.
                Deleting your account also revokes its sessions and removes saved tenders.
              </p>
              <Button
                disabled={pending}
                onClick={() => {
                  if (window.confirm('Delete your business profile, assessments and checklists?'))
                    void action('business-profile', 'DELETE');
                }}
                leadingIcon={Trash2}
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
                <Button leadingIcon={Trash2} type="submit" disabled={pending}>
                  Delete account
                </Button>
              </form>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

function Dashboard({ demo }: { demo: boolean }) {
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
      <PageHeading
        title="Dashboard"
        actions={
          <Link
            href={demo ? '/development/tenders' : '/tenders'}
            className={buttonClass('primary')}
          >
            <Compass size={17} aria-hidden="true" /> Discover tenders
          </Link>
        }
      />
      {error && <ErrorState message={error} />}
      {!data && !error && <LoadingState label="Loading workspace…" />}
      {data && <WorkspaceHome data={data} demo={demo} />}
    </div>
  );
}

function PrivateAccount({
  screen,
  demo,
  next,
  googleAvatar,
}: {
  screen: string;
  demo: boolean;
  next: string;
  googleAvatar?: string;
}) {
  const router = useRouter();
  const path = usePathname();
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
        if (e instanceof AccountError && e.status === 401)
          router.replace(demo ? '/account/login' : signInPath(path));
        else setError(e.message);
      });
    return () => {
      here = false;
    };
  }, [demo, path, router]);
  if (error) return <ErrorState message={error} onRetry={() => location.reload()} />;
  if (!user) return <LoadingState layout={screen} label="Checking your session…" />;
  return (
    <>
      <nav
        aria-label="Account pages"
        className="account-fallback-nav mb-5 flex flex-wrap gap-4 text-primary"
      >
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
            <LogOut size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Sign out
          </button>
        ) : (
          <Link href="/account/settings">Account settings</Link>
        )}
      </nav>
      {screen === 'settings' ? (
        <Settings user={user} googleAvatar={googleAvatar} />
      ) : screen === 'onboarding' ? (
        <Onboarding account={user} next={next} />
      ) : screen === 'notifications' ? (
        <NotificationCenter demo={demo} />
      ) : screen === 'searches' ? (
        <SavedSearches />
      ) : demo ? (
        <Dashboard demo />
      ) : (
        <Desk user={user} screen={screen} />
      )}
    </>
  );
}

export function AccountPages({
  googleFailed = false,
  googleAvatar,
  screen,
  next,
  demo = false,
}: {
  googleFailed?: boolean;
  googleAvatar?: string;
  screen: string;
  next: string;
  demo?: boolean;
}) {
  if (screen === 'continue') return <ContinueSession next={next} />;
  return Object.hasOwn(authTitles, screen) ? (
    <AuthForm screen={screen} next={next} demo={demo} googleFailed={googleFailed} />
  ) : (
    <PrivateAccount screen={screen} demo={demo} next={next} googleAvatar={googleAvatar} />
  );
}
