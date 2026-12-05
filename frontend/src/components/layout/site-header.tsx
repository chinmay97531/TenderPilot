import Link from 'next/link';
import { Landmark, Menu, Search } from 'lucide-react';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { buttonClass } from '@/components/ui/button';
import { WorkspaceMenu } from '@/components/layout/workspace-menu';
import { Dialog } from '@/components/ui/dialog';

const links = [
  { href: '/tenders', label: 'Explore' },
  { href: '/#features', label: 'Features' },
  { href: '/#how-it-works', label: 'How it works' },
  { href: '/#resources', label: 'Resources' },
  { href: '/account/dashboard', label: 'Workspace' },
];

export function SiteHeader({ demo = false }: { demo?: boolean }) {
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
      <header className="sticky top-3 z-40 shell pt-3">
        <div className="glass-elevated flex min-h-16 items-center justify-between gap-3 px-3 sm:px-4">
          <Link
            href={home}
            className="flex shrink-0 items-center gap-2.5 rounded-md font-semibold tracking-tight"
          >
            <span className="grid size-9 place-items-center rounded-lg bg-primary text-primary-foreground">
              <Landmark size={19} aria-hidden="true" />
            </span>
            TenderPilot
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
                    <button className="control">Search catalog</button>
                  </form>
                </Dialog>
                <WorkspaceMenu />
              </>
            )}
          </div>
          <div className="lg:hidden">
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
                  <button className="control">Search</button>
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
