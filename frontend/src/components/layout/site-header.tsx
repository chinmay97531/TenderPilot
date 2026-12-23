'use client';

import { Search, Menu } from 'lucide-react';
import { usePathname } from 'next/navigation';
import { TerminalHeader } from '@/features/terminal/header';
import Link from 'next/link';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { BrandLogo } from '@/components/ui/brand-logo';
import { buttonClass } from '@/components/ui/button';
import { WorkspaceMenu } from '@/components/layout/workspace-menu';
import { Dialog } from '@/components/ui/dialog';

const links = [
  { href: '/tenders', label: 'Explore' },
  { href: '/about#features', label: 'Features' },
  { href: '/about#how-it-works', label: 'How it works' },
  { href: '/about#resources', label: 'Resources' },
  { href: '/account/dashboard', label: 'Workspace' },
];

export function SiteHeader({ demo = false }: { demo?: boolean }) {
  const path = usePathname();
  if (!demo && path === '/') return <TerminalHeader />;
  const home = demo ? '/development' : '/';
  const catalog = demo ? '/development/tenders' : '/tenders';
  const navigation = demo
    ? [
        { href: catalog, label: 'Synthetic tenders' },
        { href: '/account/dashboard', label: 'Bidder workspace' },
      ]
    : links;
  return (
    <>
      <header className="sticky top-2 z-40 shell pt-2">
        <div className="glass-elevated flex min-h-14 items-center justify-between gap-3 px-3 sm:px-4">
          <Link
            href={home}
            className="flex shrink-0 items-center gap-2.5 rounded-md font-semibold tracking-tight"
          >
            <BrandLogo size={34} />
          </Link>
          <nav aria-label="Main navigation" className="hidden items-center gap-5 lg:flex xl:gap-7">
            {navigation.map(({ href, label }) => (
              <Link
                key={href}
                href={href}
                className="rounded-sm text-sm font-medium text-muted-foreground hover:text-primary"
              >
                {label}
              </Link>
            ))}
          </nav>
          <div className="hidden items-center gap-3 lg:flex">
            <ThemeToggle />
            {demo ? (
              <Link href="/account/login" className={buttonClass('primary', 'whitespace-nowrap')}>
                Bidder sign-in
              </Link>
            ) : (
              <>
                <Dialog
                  shortcut
                  title="Search tenders"
                  trigger={
                    <>
                      <Search size={16} aria-hidden="true" /> Search
                    </>
                  }
                >
                  <form action="/tenders" className="flex flex-wrap gap-2">
                    <input
                      aria-label="Tender title or reference"
                      name="q"
                      type="search"
                      className="control min-w-0 flex-1"
                      maxLength={120}
                      required
                    />
                    <button className="control">
                      <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />{' '}
                      Search catalog
                    </button>
                  </form>
                </Dialog>
                <WorkspaceMenu />
              </>
            )}
          </div>
          <div className="flex items-center gap-2 lg:hidden">
            {!demo && (
              <Link href="/sign-in" className="text-sm text-primary">
                Sign in
              </Link>
            )}
            <Dialog
              title="Navigation"
              trigger={
                <>
                  <Menu size={17} aria-hidden="true" /> Menu
                </>
              }
            >
              <nav aria-label="Mobile navigation" className="mb-5 grid gap-1">
                {navigation.map(({ href, label }) => (
                  <a
                    key={href}
                    href={href}
                    data-dialog-close
                    className="rounded-lg px-3 py-3 font-medium hover:bg-muted"
                  >
                    {label}
                  </a>
                ))}
              </nav>
              {!demo && (
                <form action="/tenders" className="mb-4 flex flex-wrap gap-2">
                  <input
                    aria-label="Search tender catalog"
                    name="q"
                    type="search"
                    className="control min-w-0 flex-1"
                    maxLength={120}
                    required
                  />
                  <button className="control">
                    <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />{' '}
                    Search
                  </button>
                </form>
              )}
              <ThemeToggle />
            </Dialog>
          </div>
        </div>
      </header>
    </>
  );
}
