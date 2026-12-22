'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import {
  Bell,
  Bookmark,
  ClipboardCheck,
  Compass,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-react';
import { BrandLogo } from '@/components/ui/brand-logo';
import { accountInitials, UserAvatar, WorkspaceUser } from '@/features/account/avatar';
import { Dialog } from '@/components/ui/dialog';
import { ThemeToggle } from './theme-toggle';
import { accountRequest } from '@/features/account/client';
import { protectedPath } from '@/features/account/routes';
import type { UserAccount } from '@/features/account/types';

const dashboard = '/account/dashboard';
const destinations = [
  { href: dashboard, label: 'Dashboard', icon: LayoutDashboard },
  { href: '/tenders', label: 'Discover tenders', icon: Compass },
  { href: dashboard + '#recommended', label: 'Recommendations', icon: Sparkles },
  { href: dashboard + '#deadlines', label: 'Upcoming deadlines', icon: ClipboardCheck },
  { href: dashboard + '#saved-tenders', label: 'Saved tenders', icon: Bookmark },
  { href: '/assistant', label: 'AI assistant', icon: Sparkles },
  { href: dashboard + '#eligibility-assessments', label: 'Eligibility', icon: ShieldCheck },
  { href: dashboard + '#bid-preparation', label: 'Bid preparation', icon: ClipboardCheck },
  { href: '/account/searches', label: 'Saved searches', icon: Search },
  { href: '/account/notifications', label: 'Notifications', icon: Bell },
  { href: '/account/onboarding', label: 'Business profile', icon: UserRound },
  { href: '/account/settings', label: 'Settings', icon: Settings },
];

function CommandPalette({ onNavigate }: { onNavigate: (hash: string) => void }) {
  const [term, setTerm] = useState('');
  const matches = destinations.filter(({ label }) =>
    label.toLowerCase().includes(term.toLowerCase().trim()),
  );
  return (
    <>
      <form action="/tenders" className="flex flex-wrap gap-2" onReset={() => setTerm('')}>
        <input
          aria-label="Tender title or reference"
          placeholder="Find a tender or jump to a view"
          name="q"
          type="search"
          className="control min-w-0 flex-1"
          maxLength={180}
          value={term}
          onChange={(e) => setTerm(e.target.value)}
          required
        />
        <button className="control">Search catalog</button>
      </form>
      <p className="mt-4 mb-2 text-xs font-semibold uppercase tracking-widest text-muted-foreground">
        Workspace shortcuts
      </p>
      <nav aria-label="Workspace shortcuts" className="grid max-h-[45dvh] gap-1 overflow-auto">
        {matches.map(({ label, href, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className="workspace-nav-link"
            data-dialog-close
            onNavigate={() => onNavigate(href.includes('#') ? '#' + href.split('#')[1] : '')}
          >
            <Icon size={16} aria-hidden />
            {label}
          </Link>
        ))}
      </nav>
      {!matches.length && <p role="status">No shortcuts match. Press Enter to search tenders.</p>}
    </>
  );
}

function activeDestination(path: string, hash: string) {
  if (path.endsWith('/eligibility')) return dashboard + '#eligibility-assessments';
  if (path.endsWith('/preparation')) return dashboard + '#bid-preparation';
  if (path.startsWith('/tenders/')) return '/tenders';
  if (path === dashboard || path === '/account') return dashboard + hash;
  return path;
}

function Navigation({
  active,
  unread,
  collapsed = false,
  onNavigate,
}: {
  active: string;
  unread: number;
  collapsed?: boolean;
  onNavigate: (hash: string) => void;
}) {
  return (
    <nav aria-label="Workspace navigation" className="workspace-navigation">
      {destinations.map(({ href, label, icon: Icon }, index) => (
        <Link
          key={href}
          href={href}
          aria-current={active === href ? (href.includes('#') ? 'location' : 'page') : undefined}
          data-dialog-close
          onNavigate={() => onNavigate(href.includes('#') ? '#' + href.split('#')[1] : '')}
          className={'workspace-nav-link' + (index === 9 ? ' workspace-nav-group' : '')}
          title={collapsed ? label : undefined}
        >
          <Icon size={17} aria-hidden="true" />
          <span className={collapsed ? 'sr-only' : undefined}>{label}</span>
          {!collapsed && href === '/account/notifications' && unread > 0 && (
            <span className="workspace-count" aria-label={unread + ' unread'}>
              {unread}
            </span>
          )}
        </Link>
      ))}
    </nav>
  );
}

function subscribeOnline(change: () => void) {
  window.addEventListener('online', change);
  window.addEventListener('offline', change);
  return () => {
    window.removeEventListener('online', change);
    window.removeEventListener('offline', change);
  };
}

export function WorkspaceChrome({
  children,
  publicHeader,
  mayHaveSession,
}: {
  children: ReactNode;
  publicHeader: ReactNode;
  mayHaveSession: boolean;
}) {
  const path = usePathname();
  const online = useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );
  const eligible =
    path.startsWith('/account') || path.startsWith('/tenders') || path === '/assistant';
  const shouldVerify = eligible && (mayHaveSession || protectedPath(path));
  const [session, setSession] = useState<{ user: UserAccount; unread: number } | null>();
  const [collapsed, setCollapsed] = useState(false);
  const [hash, setHash] = useState('');
  useEffect(() => {
    if (!shouldVerify) return;
    let active = true;
    void accountRequest<UserAccount>('auth/me')
      .then((user) => {
        if (!active) return;
        setSession((prior) => ({ user, unread: prior?.user.id === user.id ? prior.unread : 0 }));
        return accountRequest<{ unread: number }>('notifications/unread-count')
          .then(({ unread }) => {
            if (active) setSession({ user, unread });
          })
          .catch(() => undefined);
      })
      .catch(() => {
        if (active) setSession(null);
      });
    return () => {
      active = false;
    };
  }, [path, shouldVerify]);

  useEffect(() => {
    function update() {
      setHash(window.location.hash);
    }
    update();
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, [path]);

  const active = activeDestination(path, hash);
  const title = destinations.find((item) => item.href === active)?.label ?? 'Workspace';
  const checking = shouldVerify && session === undefined;
  const inWorkspace = eligible && !!session;
  const { user, unread } = session ?? { user: null, unread: 0 };

  return (
    <div
      className={inWorkspace || checking ? 'workspace-frame' : undefined}
      data-collapsed={collapsed}
    >
      {checking && <aside className="workspace-rail glass-sidebar" aria-hidden="true" />}
      {inWorkspace && user && (
        <aside className="workspace-rail glass-sidebar">
          <Link href={dashboard} aria-label="TenderPilot workspace" className="workspace-brand">
            <BrandLogo size={36} iconOnly={collapsed} />
          </Link>
          <Navigation active={active} unread={unread} collapsed={collapsed} onNavigate={setHash} />
          <div className="workspace-rail-footer">
            <Link href="/account/settings" className="workspace-profile" title={user.full_name}>
              <UserAvatar userId={user.id} name={user.full_name} />
              {!collapsed && <span className="truncate">{user.full_name}</span>}
            </Link>
            <button
              type="button"
              className="workspace-icon"
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              onClick={() => setCollapsed((value) => !value)}
            >
              {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
            </button>
          </div>
        </aside>
      )}
      <div className="workspace-main">
        {inWorkspace && user ? (
          <header className="workspace-topbar glass-navigation">
            <div className="workspace-top-title">
              <div className="workspace-mobile-menu">
                <Dialog
                  title="Workspace navigation"
                  trigger={
                    <>
                      <Menu size={17} aria-hidden="true" /> Menu
                    </>
                  }
                >
                  <Link href={dashboard} className="mb-3 inline-flex" data-dialog-close>
                    <BrandLogo size={36} />
                  </Link>
                  <Navigation active={active} unread={unread} onNavigate={setHash} />
                  <div className="mt-3">
                    <ThemeToggle />
                  </div>
                </Dialog>
              </div>
              <span className="truncate font-semibold">{title}</span>
            </div>
            <div className="workspace-top-actions">
              <Dialog
                title="Search tenders"
                shortcut
                trigger={
                  <>
                    <Search size={16} aria-hidden="true" />
                    <span className="sr-only sm:not-sr-only">Search tenders</span>
                    <kbd className="hidden text-xs lg:inline">⌘ K</kbd>
                  </>
                }
              >
                <CommandPalette onNavigate={setHash} />
              </Dialog>
              <div className="hidden md:flex">
                <ThemeToggle />
              </div>
              <Link
                href="/account/notifications"
                className="workspace-icon"
                aria-label={unread ? 'Notifications, ' + unread + ' unread' : 'Notifications'}
                title="Notifications"
              >
                <Bell size={18} aria-hidden="true" />
                {unread > 0 && <span className="workspace-unread-dot" />}
              </Link>
              <details className="workspace-profile-menu">
                <summary
                  className="workspace-profile"
                  aria-label={
                    accountInitials(user.full_name) + ' · Account menu for ' + user.full_name
                  }
                >
                  <UserAvatar userId={user.id} name={user.full_name} />
                </summary>
                <div className="glass-dropdown">
                  <div className="flex items-center gap-2 px-2">
                    <UserAvatar userId={user.id} name={user.full_name} />
                    <p className="truncate text-sm font-semibold">{user.full_name}</p>
                  </div>
                  <Link href="/account/settings" className="workspace-nav-link">
                    Account settings
                  </Link>
                  <Link href="/account/onboarding" className="workspace-nav-link">
                    Business profile
                  </Link>
                  <div className="md:hidden">
                    <ThemeToggle />
                  </div>
                </div>
              </details>
            </div>
          </header>
        ) : checking ? (
          <div className="workspace-topbar glass-navigation" aria-hidden="true" />
        ) : (
          publicHeader
        )}
        {!online && (
          <p role="status" className="shell my-3 rounded-lg border border-warning p-3 text-sm">
            You’re offline. Displayed deadlines may be out of date. Reconnect before saving changes.
          </p>
        )}
        <WorkspaceUser.Provider value={user}>{children}</WorkspaceUser.Provider>
      </div>
    </div>
  );
}
