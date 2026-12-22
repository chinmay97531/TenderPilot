import type { Metadata } from 'next';
import Link from 'next/link';
import { BrandLogo } from '@/components/ui/brand-logo';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { ArchiveReview } from '@/features/real/archive-review';

export const metadata: Metadata = {
  title: 'Real tender review | TenderPilot',
  description:
    'Compare bidder profiles against archived IIT Kanpur notices and trace the original clauses.',
};

export default function RealTenderPage() {
  return (
    <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-7">
      <header className="flex flex-wrap items-center justify-between gap-4 py-5">
        <Link href="/" prefetch={false}>
          <BrandLogo />
        </Link>
        <nav
          aria-label="Demonstrations"
          className="flex flex-wrap items-center gap-5 text-sm font-medium"
        >
          <Link href="/judges" className="py-3">
            Judge dashboard
          </Link>
          <Link href="/demo" className="py-3">
            Sample demo
          </Link>
          <ThemeToggle />
        </nav>
      </header>
      <main id="main-content" className="mt-6 sm:mt-10">
        <p className="text-xs font-bold uppercase tracking-widest text-primary">
          IIT Kanpur · Archived notices
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-5xl">
          Would you have qualified?
        </h1>
        <p className="mt-4 mb-7 max-w-2xl text-muted-foreground">
          Compare illustrative profiles at the original cutoff. These tenders have closed. Checks
          run locally on selected conditions from the PDFs. No live AI or account required.
        </p>
        <ArchiveReview />
      </main>
    </div>
  );
}
