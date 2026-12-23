import { Search, Menu, Play } from 'lucide-react';
import Link from 'next/link';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { BrandLogo } from '@/components/ui/brand-logo';
import { Dialog } from '@/components/ui/dialog';
import s from './terminal.module.css';

const nav = [
  ['Product', '#product'],
  ['Explore Tenders', '/tenders'],
  ['How It Works', '#how-it-works'],
  ['Engineering', '/engineering'],
  ['Judge Experience', '/judge'],
];
function SearchForm() {
  return (
    <form action="/tenders" className="flex gap-2 py-3">
      <input
        type="search"
        name="q"
        required
        maxLength={120}
        className="control min-w-0 flex-1"
        aria-label="Tender title or reference"
        placeholder="Tender title or reference"
      />
      <button className="control">
        <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" /> Search
      </button>
    </form>
  );
}
export function TerminalHeader() {
  const links = nav.map(([name, href]) => (
    <Link data-dialog-close key={href} href={href} prefetch={false}>
      {name}
    </Link>
  ));
  return (
    <header className={s.header}>
      <div className={s.wrap}>
        <Link href="/" className="text-xl">
          <BrandLogo size={36} />
        </Link>
        <nav aria-label="Main navigation">{links}</nav>
        <div className={s.controls}>
          <div className="hidden xl:block">
            <Dialog
              title="Search tenders"
              shortcut
              trigger={
                <>
                  <Search size={17} aria-hidden />
                  <span className="sr-only">Search tenders</span>
                </>
              }
            >
              <SearchForm />
            </Dialog>
          </div>
          <div className="hidden xl:block">
            <ThemeToggle />
          </div>
          <Link href="/sign-in" className="hidden md:block">
            Sign In
          </Link>
          <Link href="/judge" className={s.launch}>
            <Play size={14} fill="currentColor" aria-hidden />
            Launch demo
          </Link>
          <div className="xl:hidden">
            <Dialog
              title="Navigation"
              trigger={
                <>
                  <Menu size={19} aria-hidden />
                  <span className="sr-only">Menu</span>
                </>
              }
            >
              <nav aria-label="Mobile navigation" className="grid gap-1">
                {links}
                <Link href="/sign-in" data-dialog-close>
                  Sign In
                </Link>
              </nav>
              <SearchForm />
              <ThemeToggle />
            </Dialog>
          </div>
        </div>
      </div>
    </header>
  );
}
