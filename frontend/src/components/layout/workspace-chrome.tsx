'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import {
  Bell,
  CalendarClock,
  Building2,
  SunMoon,
  FileSearch,
  Code2,
  Trophy,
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
} from 'lucide-react';
import { useTheme } from 'next-themes';
import type { SavedItem } from '@/features/account/workspace-home';
import { FloatingAssistant } from '@/features/assistant/floating';
import { HeaderMenus } from '@/features/account/header-menus';
import { BrandLogo } from '@/components/ui/brand-logo';
import { UserAvatar, WorkspaceUser } from '@/features/account/avatar';
import { Dialog } from '@/components/ui/dialog';
import { ThemeToggle } from './theme-toggle';
import { accountRequest } from '@/features/account/client';
import { protectedPath } from '@/features/account/routes';
import type { UserAccount } from '@/features/account/types';

const dashboard = '/account/dashboard';
const destinations = [
  { href: dashboard, label: 'Dashboard', icon: LayoutDashboard },
  { href: '/tenders', label: 'Discover tenders', icon: Compass },
  { href: '/account/recommendations', label: 'Recommendations', icon: Sparkles },
  { href: '/account/deadlines', label: 'Upcoming deadlines', icon: CalendarClock },
  { href: '/account/saved-tenders', label: 'Saved tenders', icon: Bookmark },
  { href: '/assistant', label: 'AI assistant', icon: Sparkles },
  { href: '/account/eligibility', label: 'Eligibility', icon: ShieldCheck },
  { href: '/account/bid-preparation', label: 'Bid preparation', icon: ClipboardCheck },
  { href: '/account/searches', label: 'Saved searches', icon: Search },
  { href: '/account/notifications', label: 'Notifications', icon: Bell },
  { href: '/account/onboarding', label: 'Business profile', icon: Building2 },
  { href: '/account/settings', label: 'Settings', icon: Settings },
];

function CommandPalette() {
  const { resolvedTheme, setTheme } = useTheme();
  const [saved, setSaved] = useState<SavedItem[]>([]);
  const extra = [
    { label: 'Engineering', href: '/engineering', icon: Code2 },
    { label: 'Judge experience', href: '/judge', icon: Trophy },
  ];

  const [term, setTerm] = useState('');
  const matches = [...destinations, ...extra].filter(({ label }) =>
    label.toLowerCase().includes(term.toLowerCase().trim()),
  );
  return (
    <>
      <form
        onFocus={() => {
          if (!saved.length)
            void accountRequest<SavedItem[]>('saved-tenders')
              .then(setSaved)
              .catch(() => undefined);
        }}
        action="/tenders"
        className="flex flex-wrap gap-2"
        onReset={() => setTerm('')}
      >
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
        <button className="control flex items-center gap-2">
          <Search size={16} />
          Search catalog
        </button>
      </form>
      <p className="mt-4 mb-2 text-xs font-semibold uppercase tracking-widest text-muted-foreground">
        Workspace shortcuts
      </p>
      <nav aria-label="Workspace shortcuts" className="grid max-h-[45dvh] gap-1 overflow-auto">
        {term.trim() &&
          saved
            .filter(({ tender: t }) =>
              [t.title, t.reference_number, t.organization]
                .join(' ')
                .toLowerCase()
                .includes(term.toLowerCase().trim()),
            )
            .map(({ tender: t }) => (
              <Link
                className="workspace-nav-link"
                key={t.id}
                href={'/tenders/' + t.id}
                data-dialog-close
              >
                <FileSearch size={17} />
                Saved · {t.title}
              </Link>
            ))}
        {matches.map(({ label, href, icon: Icon }) => (
          <Link key={href} href={href} className="workspace-nav-link" data-dialog-close>
            <Icon size={16} aria-hidden />
            {label}
          </Link>
        ))}
        <button
          className="workspace-nav-link"
          data-dialog-close
          onClick={() => setTheme(resolvedTheme === 'dark' ? 'light' : 'dark')}
        >
          <SunMoon size={17} />
          Switch to {resolvedTheme === 'dark' ? 'light' : 'dark'} theme
        </button>
      </nav>
      {!matches.length && <p role="status">No shortcuts match. Press Enter to search tenders.</p>}
    </>
  );
}

function activeDestination(path: string) {
  if (path.endsWith('/eligibility')) return '/account/eligibility';
  if (path.endsWith('/preparation')) return '/account/bid-preparation';
  if (path.startsWith('/tenders/')) return '/tenders';
  if (path === dashboard || path === '/account') return dashboard;
  return path;
}

function Navigation({
  active,
  unread,
  collapsed = false,
}: {
  active: string;
  unread: number;
  collapsed?: boolean;
}) {
  return (
    <nav aria-label="Workspace navigation" className="workspace-navigation">
      {destinations.map(({ href, label, icon: Icon }, index) => (
        <Link
          key={href}
          href={href}
          aria-current={active === href ? (href.includes('#') ? 'location' : 'page') : undefined}
          data-dialog-close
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
    let alive = true;
    function update() {
      void accountRequest<{ unread: number }>('notifications/unread-count')
        .then(({ unread }) => {
          if (alive) setSession((prev) => (prev ? { ...prev, unread } : prev));
        })
        .catch(() => undefined);
    }
    function restore(e: PageTransitionEvent) {
      if (e.persisted && shouldVerify) window.location.reload();
    }
    window.addEventListener('pageshow', restore);
    window.addEventListener('alerts-changed', update);
    return () => {
      alive = false;
      window.removeEventListener('alerts-changed', update);
      window.removeEventListener('pageshow', restore);
    };
  }, [shouldVerify]);
  const active = activeDestination(path);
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
          <Navigation active={active} unread={unread} collapsed={collapsed} />
          {!collapsed && (
            <Link href="/assistant" className="rail-assist pane">
              <Sparkles size={20} /> Ask TenderPilot
            </Link>
          )}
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
                  <Navigation active={active} unread={unread} />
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
                <CommandPalette key={user.id + path} />
              </Dialog>
              <div className="hidden md:flex">
                <ThemeToggle />
              </div>
              <FloatingAssistant />
              <HeaderMenus key={user.id + path} user={user} unread={unread} />
            </div>
          </header>
        ) : checking ? (
          <div className="workspace-topbar glass-navigation" aria-hidden="true" />
        ) : (
          publicHeader
        )}
        {!inWorkspace && !checking && <FloatingAssistant />}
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
