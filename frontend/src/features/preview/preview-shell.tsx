'use client';

import Link from 'next/link';
import { Command, Landmark, Menu, PanelLeftClose, PanelLeftOpen, Search } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { cn } from '@/lib/utils';
import { navigation, previewHref, screens, type PreviewScreen } from './preview-routes';

function PreviewNavigation({
  current,
  compact = false,
  mobile = false,
}: {
  current: PreviewScreen;
  compact?: boolean;
  mobile?: boolean;
}) {
  return (
    <nav
      aria-label={mobile ? 'Mobile prototype navigation' : 'Prototype screens'}
      className="grid gap-1"
    >
      {navigation.map((screen) => {
        const { label, Icon } = screens[screen];
        return (
          <Link
            key={screen}
            href={previewHref(screen)}
            data-dialog-close={mobile ? true : undefined}
            aria-current={screen === current ? 'page' : undefined}
            aria-label={label}
            title={compact ? label : undefined}
            className={cn(
              'flex min-h-11 items-center gap-2.5 rounded-lg px-2.5 text-sm hover:bg-muted',
              compact && 'justify-center px-0',
              screen === current ? 'bg-muted font-semibold text-primary' : 'text-muted-foreground',
            )}
          >
            <Icon size={17} aria-hidden="true" className="shrink-0" />
            {!compact && label}
          </Link>
        );
      })}
    </nav>
  );
}

function CommandLinks() {
  const [query, setQuery] = useState('');
  const matches = navigation.filter((screen) =>
    screens[screen].label.toLowerCase().includes(query.trim().toLowerCase()),
  );
  return (
    <>
      <label className="flex items-center gap-2">
        <Search size={17} className="text-primary" aria-hidden="true" />
        <span className="sr-only">Find a prototype</span>
        <input
          className="control"
          placeholder="Find a prototype…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <nav aria-label="Matching prototypes" className="mt-3 grid max-h-64 gap-1 overflow-y-auto">
        {matches.map((screen) => (
          <Link
            key={screen}
            href={previewHref(screen)}
            data-dialog-close
            className="inline-flex min-h-11 items-center rounded-lg px-3 text-sm hover:bg-muted"
          >
            {screens[screen].label}
          </Link>
        ))}
        {!matches.length && (
          <p className="py-3 text-sm text-muted-foreground">No matching screens.</p>
        )}
      </nav>
    </>
  );
}

export function PreviewShell({
  current,
  children,
}: {
  current: PreviewScreen;
  children: ReactNode;
}) {
  const [collapsed, setCollapsed] = useState(false);
  return (
    <div
      className={cn(
        'shell grid items-start gap-5 py-5 lg:gap-6',
        collapsed ? 'lg:grid-cols-[4.75rem_minmax(0,1fr)]' : 'lg:grid-cols-[15.5rem_minmax(0,1fr)]',
      )}
    >
      <aside className="glass hidden min-w-0 p-3 lg:block" aria-label="Workspace sidebar">
        <div
          className={cn(
            'mb-4 flex items-center gap-1.5',
            collapsed ? 'justify-center' : 'justify-between',
          )}
        >
          {!collapsed && (
            <Link href="/preview" className="flex items-center gap-2 px-2 font-semibold">
              <Landmark size={20} className="text-primary" aria-hidden="true" /> TenderPilot
            </Link>
          )}
          <Button
            variant="ghost"
            className="w-11 shrink-0 px-0"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
          >
            {collapsed ? (
              <PanelLeftOpen size={19} aria-hidden="true" />
            ) : (
              <PanelLeftClose size={19} aria-hidden="true" />
            )}
          </Button>
        </div>
        <PreviewNavigation current={current} compact={collapsed} />
      </aside>

      <div className="min-w-0 space-y-5">
        <header className="glass-elevated flex flex-wrap items-center justify-between gap-3 p-3 sm:px-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="lg:hidden">
              <Dialog
                title="Workspace navigation"
                trigger={
                  <>
                    <Menu size={16} aria-hidden="true" /> Menu
                  </>
                }
              >
                <PreviewNavigation current={current} mobile />
              </Dialog>
            </div>
            <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm">
              {current === 'overview' ? (
                <span aria-current="page" className="font-medium">
                  Workspace overview
                </span>
              ) : (
                <>
                  <Link href="/preview" className="text-muted-foreground hover:text-primary">
                    Workspace
                  </Link>
                  <span aria-hidden="true">/</span>
                  <span aria-current="page" className="font-medium">
                    {screens[current].label}
                  </span>
                </>
              )}
            </nav>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Dialog
              title="Find a prototype screen"
              shortcut
              trigger={
                <>
                  <Command size={16} aria-hidden="true" /> Jump to screen
                </>
              }
            >
              <CommandLinks />
            </Dialog>
            <Link
              href="/preview/notifications"
              className="grid size-11 place-items-center rounded-lg border border-border bg-card"
              aria-label="Preview notifications"
            >
              <screens.notifications.Icon size={18} aria-hidden="true" />
            </Link>
            <ThemeToggle />
          </div>
        </header>
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted px-4 py-2 text-sm">
          <p>
            <strong>Illustrative prototype.</strong>{' '}
            {current === 'overview' || current === 'explore'
              ? 'Public tender data from the catalog.'
              : 'Example data and local interactions only.'}
          </p>
          <Link
            href="/"
            className="inline-flex min-h-11 items-center font-medium text-primary hover:underline"
          >
            Return to public site
          </Link>
        </div>
        <main id="main-content" className="min-w-0">
          {children}
        </main>
      </div>
    </div>
  );
}
