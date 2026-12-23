import {
  Search,
  CalendarClock,
  ClipboardCheck,
  Files,
  Layers,
  ListFilter,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { BrandLogo } from '@/components/ui/brand-logo';
import Link from 'next/link';
import { Suspense } from 'react';
import { HomeOpportunities } from '@/features/account/home-opportunities';
import { Button, buttonClass } from '@/components/ui/button';
import { BackendStatus } from '@/features/status/backend-status';
import { LatestLoading, LatestTenders } from '@/features/tenders/latest-tenders';
import { latestObserved, readOverview } from '@/features/tenders/catalog-api';
import { closingDate, tenderKind } from '@/features/tenders/catalog';
import { apiFailure } from '@/lib/api-client';
import { connection } from 'next/server';

const capabilities = [
  {
    icon: ListFilter,
    title: 'Smart tender discovery',
    description:
      'Search published notices by keyword, reference, location, or deadline. Open the source documents directly.',
    href: '/tenders',
  },
  {
    icon: ShieldCheck,
    title: 'AI eligibility assessment',
    description:
      'Compare tender requirements with your business profile and see which prerequisites need attention.',
    href: '/tenders',
  },
  {
    icon: Files,
    title: 'Tender document intelligence',
    description:
      'Extract requirements and deadlines with references back to the official documents.',
    href: '/assistant',
  },
  {
    icon: Sparkles,
    title: 'Personalized recommendations',
    description: 'Find opportunities aligned with your business, capacity, and experience.',
    href: '/account/dashboard',
  },
  {
    icon: Layers,
    title: 'Bid preparation workspace',
    description: 'Keep documents, preparation tasks, and amendments together for each bid.',
    href: '/account/dashboard',
  },
  {
    icon: ClipboardCheck,
    title: 'Pre-submission risk audit',
    description: 'Review missing or unverified requirements before submitting a bid.',
    href: '/account/dashboard',
  },
];

const steps = [
  ['Discover a tender', 'Search notices by what you supply and where you operate.'],
  ['Review eligibility', 'Read the buyer’s requirements and any published exemptions.'],
  [
    'Prepare documents',
    'Gather the certificates, declarations, and financial records the tender requests.',
  ],
  [
    'Submit on the official portal',
    'Check amendments and deadlines before submitting your bid through the source.',
  ],
];

async function ProductPreview() {
  await connection();
  let result;
  let error;
  try {
    result = await latestObserved();
  } catch (issue) {
    error = apiFailure(issue, 'The tender catalog is temporarily unavailable.');
  }
  const tender = result?.items[0];

  return (
    <aside aria-label="Latest public notice" className="glass overflow-hidden">
      <div className="border-b border-border px-5 py-3 text-sm font-semibold">
        Latest public notice
      </div>
      <div className="space-y-3 p-5 sm:p-6">
        {tender ? (
          <>
            <p className="break-all font-mono text-xs tracking-wide text-primary">
              {tender.reference_number}
            </p>
            <h2 className="text-lg font-semibold">
              <Link href={`/tenders/${tender.id}`} className="hover:underline">
                {tender.title}
              </Link>
            </h2>
            <p className="text-sm text-muted-foreground">
              {[
                tender.source_name,
                tenderKind(tender) === 'R' ? 'Reverse auction' : null,
                tender.organization ?? tender.department,
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
            <div className="surface flex items-center gap-2 p-3 text-sm">
              <CalendarClock size={16} aria-hidden="true" className="text-primary" />
              {tender.closes_at ? closingDate(tender.closes_at) : 'Deadline not disclosed'}
            </div>
          </>
        ) : (
          <p role={error ? 'alert' : undefined} className="text-sm text-muted-foreground">
            {error ?? 'There are no publicly available tenders in the catalog.'}
          </p>
        )}
        <Link href="/tenders" className={buttonClass('ghost', 'px-0 text-primary')}>
          Browse the catalog
        </Link>
      </div>
    </aside>
  );
}

async function BrowseCategories() {
  await connection();
  const result = await readOverview().catch(() => null);
  if (!result?.categories.length) return null;
  return (
    <section
      className="space-y-4 border-t border-border py-10"
      aria-labelledby="categories-heading"
    >
      <h2 id="categories-heading" className="text-2xl font-semibold tracking-tight">
        Browse by category
      </h2>
      <ul className="flex flex-wrap gap-2">
        {result.categories.slice(0, 8).map(({ label }) => (
          <li key={label}>
            <Link className="control" href={'/tenders?' + new URLSearchParams({ category: label })}>
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Home() {
  return (
    <main id="main-content" className="shell">
      <section className="grid items-center gap-8 pt-14 pb-13 lg:grid-cols-[1.1fr_0.9fr] lg:gap-12 lg:pt-21 lg:pb-17">
        <div className="min-w-0">
          <p className="mb-4 text-sm font-semibold text-primary">Public procurement in India</p>
          <h1 className="max-w-[12ch] text-[clamp(2.6rem,6.6vw,4rem)] leading-[1.06] font-semibold tracking-[-0.055em]">
            Discover the right government tenders.{' '}
            <span className="text-primary">Bid with confidence.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-relaxed text-muted-foreground sm:text-lg">
            Find relevant opportunities, review eligibility, compare authorized tender documents,
            and prepare your next bid with evidence-backed AI.
          </p>
          <form
            action="/tenders"
            className="glass mt-7 flex max-w-xl flex-wrap items-center gap-2 p-2"
          >
            <label className="flex min-w-40 flex-1 items-center gap-2 pl-2 text-muted-foreground">
              <Search size={19} aria-hidden="true" className="shrink-0 text-primary" />
              <span className="sr-only">Find tenders by keyword or reference</span>
              <input
                name="q"
                maxLength={180}
                placeholder="Keyword, product, or bid reference"
                className="min-h-11 min-w-0 flex-1 rounded-md bg-transparent px-1 text-sm text-foreground placeholder:text-muted-foreground"
              />
            </label>
            <Button
              variant="primary"
              type="submit"
              className="w-full sm:w-auto"
              leadingIcon={Search}
            >
              Explore tenders
            </Button>
          </form>
          <Link
            href="/assistant"
            className="mt-3 inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
          >
            Open the tender assistant
          </Link>
        </div>
        <Suspense fallback={<LatestLoading />}>
          <ProductPreview />
        </Suspense>
      </section>

      <section
        id="latest"
        className="space-y-5 border-t border-border py-10"
        aria-labelledby="latest-heading"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="latest-heading" className="text-2xl font-semibold tracking-tight">
              Latest tenders
            </h2>
            <p className="mt-1 text-muted-foreground">
              Recently observed notices in the TenderPilot catalog.
            </p>
          </div>
          <Link href="/tenders" className={buttonClass()}>
            View all tenders
          </Link>
        </div>
        <Suspense fallback={<LatestLoading />}>
          <LatestTenders />
        </Suspense>
      </section>

      <HomeOpportunities />

      <Suspense>
        <BrowseCategories />
      </Suspense>

      <section id="features" className="py-10" aria-labelledby="features-heading">
        <h2 id="features-heading" className="text-2xl font-semibold tracking-tight">
          From discovery to bid preparation
        </h2>
        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {capabilities.map(({ icon: Icon, title, description, href }, index) => (
            <article
              key={title}
              className={(index < 2 ? 'glass lg:col-span-2 ' : 'surface ') + 'p-5 sm:p-6'}
            >
              <div className="flex items-center gap-3">
                <Icon size={22} className="shrink-0 text-primary" aria-hidden="true" />
              </div>
              <h3 className="mt-4 text-lg font-semibold">{title}</h3>
              <p className="mt-2 max-w-xl leading-relaxed text-muted-foreground">{description}</p>
              <Link
                href={href}
                aria-label={title}
                className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
              >
                Explore
              </Link>
            </article>
          ))}
        </div>
      </section>

      <section
        id="how-it-works"
        className="border-t border-border py-10"
        aria-labelledby="steps-heading"
      >
        <h2 id="steps-heading" className="text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="mt-6 grid gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map(([title, text], index) => (
            <li
              key={title}
              id={index === 1 ? 'eligibility' : undefined}
              className="border-l-2 border-border px-4 sm:px-5"
            >
              <span className="grid size-8 place-items-center rounded-lg bg-muted font-mono text-sm font-semibold text-primary">
                {index + 1}
              </span>
              <h3 className="mt-3 font-semibold">{title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="glass my-6 flex flex-wrap items-center justify-between gap-4 p-6 sm:p-8">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Find your next opportunity</h2>
          <p className="mt-1 text-muted-foreground">
            Browse published notices and open the official bid documents.
          </p>
        </div>
        <Link href="/tenders" className={buttonClass('primary')}>
          Explore tenders
        </Link>
      </section>

      <footer
        id="resources"
        className="grid gap-5 border-t border-border py-8 md:grid-cols-[1fr_auto]"
      >
        <div>
          <Link href="/" aria-label="TenderPilot home">
            <BrandLogo size={32} />
          </Link>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm font-medium text-primary">
            <Link href="/tenders" className="inline-flex min-h-11 items-center hover:underline">
              Tender catalog
            </Link>
            <a
              href="https://bidplus.gem.gov.in/all-bids"
              className="inline-flex min-h-11 items-center hover:underline"
            >
              GeM BidPlus
            </a>
            <a
              href="https://nicsi.nic.in/nicsi/nicsi-gem-bids/"
              className="inline-flex min-h-11 items-center hover:underline"
            >
              NICSI GeM notices
            </a>
          </div>
        </div>
        <BackendStatus />
      </footer>
    </main>
  );
}
