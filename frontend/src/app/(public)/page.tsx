import Link from 'next/link';
import { Suspense } from 'react';
import {
  CalendarClock,
  ClipboardCheck,
  FileCheck,
  Files,
  Layers,
  ListFilter,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { Button, buttonClass } from '@/components/ui/button';
import { BackendStatus } from '@/features/status/backend-status';
import { LatestLoading, LatestTenders } from '@/features/tenders/latest-tenders';

const capabilities = [
  {
    icon: ListFilter,
    title: 'Smart tender discovery',
    description:
      'Search published notices by keyword, reference, location, or deadline. Open the source documents directly.',
    live: true,
  },
  {
    icon: ShieldCheck,
    title: 'AI eligibility assessment',
    description:
      'Compare tender requirements with your business profile and see which prerequisites need attention.',
    live: false,
  },
  {
    icon: Files,
    title: 'Tender document intelligence',
    description:
      'Extract requirements and deadlines with references back to the official documents.',
    live: false,
  },
  {
    icon: Sparkles,
    title: 'Personalized recommendations',
    description: 'Find opportunities aligned with your business, capacity, and experience.',
    live: false,
  },
  {
    icon: Layers,
    title: 'Bid preparation workspace',
    description: 'Keep documents, preparation tasks, and amendments together for each bid.',
    live: false,
  },
  {
    icon: ClipboardCheck,
    title: 'Pre-submission risk audit',
    description: 'Review missing or unverified requirements before submitting a bid.',
    live: false,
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

function ProductPreview() {
  return (
    <aside
      aria-label="Illustrative product preview"
      className="relative isolate min-w-0 px-3 pt-5 pb-4 sm:px-7 lg:px-7"
    >
      <div
        aria-hidden="true"
        className="absolute inset-x-0 top-0 bottom-9 -z-10 rounded-[2rem] border border-white/40 bg-[linear-gradient(145deg,var(--glow-blue),var(--glow-indigo))]"
      />
      <div className="glass overflow-hidden">
        <div className="flex items-center justify-between gap-2 border-b border-border/70 px-4 py-3 sm:px-5">
          <span className="inline-flex items-center gap-2 text-sm font-semibold">
            <Layers size={16} className="text-primary" aria-hidden="true" /> Bid overview
          </span>
          <span className="rounded-md bg-muted px-2 py-1 text-xs font-medium text-muted-foreground">
            Product preview
          </span>
        </div>
        <div className="space-y-4 p-4 sm:p-5">
          <div>
            <p className="font-mono text-xs tracking-wide text-primary">ILLUSTRATIVE TENDER</p>
            <h2 className="mt-1.5 text-lg font-semibold">Solar equipment supply</h2>
            <p className="mt-1 text-sm text-muted-foreground">Example procurement office</p>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <div className="surface space-y-1 p-3">
              <p className="flex items-center gap-2 text-sm font-medium">
                <CalendarClock size={16} className="text-primary" aria-hidden="true" /> Submission
              </p>
              <p className="text-sm text-muted-foreground">Deadline review</p>
            </div>
            <div className="surface space-y-1 p-3">
              <p className="flex items-center gap-2 text-sm font-medium">
                <ShieldCheck size={16} className="text-primary" aria-hidden="true" /> Eligibility
              </p>
              <p className="text-sm text-warning">Manual check needed</p>
            </div>
          </div>
          <div className="rounded-xl border border-border bg-muted/70 p-3.5">
            <p className="flex items-center gap-2 text-sm font-semibold">
              <Sparkles size={16} className="text-primary" aria-hidden="true" /> Example insight
            </p>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
              Review technical certificates and confirm the deposit rules in the official notice.
            </p>
          </div>
        </div>
      </div>
      <div className="relative -mt-1 ml-auto flex w-fit items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 text-sm font-medium shadow-sm sm:mr-[-0.5rem]">
        <FileCheck size={16} className="text-primary" aria-hidden="true" /> Required documents
      </div>
    </aside>
  );
}

export default function Home() {
  return (
    <main id="main-content" className="shell">
      <section className="grid items-center gap-8 pt-14 pb-13 lg:grid-cols-[1.1fr_0.9fr] lg:gap-12 lg:pt-21 lg:pb-17">
        <div className="min-w-0">
          <p className="mb-4 text-sm font-semibold text-primary">Public procurement in India</p>
          <h1 className="max-w-[12ch] text-[clamp(2.6rem,6.6vw,4rem)] leading-[1.06] font-semibold tracking-[-0.055em]">
            Discover the Right Tenders. <span className="text-primary">Bid with Confidence.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-relaxed text-muted-foreground sm:text-lg">
            Find relevant government tenders, review official eligibility requirements, and prepare
            for your next bid. Free for businesses and first-time applicants.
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
            <Button variant="primary" type="submit" className="w-full sm:w-auto">
              Explore tenders
            </Button>
          </form>
          <Link
            href="#eligibility"
            className="mt-3 inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
          >
            Review eligibility requirements
          </Link>
        </div>
        <ProductPreview />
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
              Recently published notices in the TenderPilot catalog.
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

      <section id="features" className="py-10" aria-labelledby="features-heading">
        <h2 id="features-heading" className="text-2xl font-semibold tracking-tight">
          From discovery to bid preparation
        </h2>
        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {capabilities.map(({ icon: Icon, title, description, live }, index) => (
            <article
              key={title}
              className={(index < 2 ? 'glass lg:col-span-2 ' : 'surface ') + 'p-5 sm:p-6'}
            >
              <div className="flex items-center gap-3">
                <Icon size={22} className="shrink-0 text-primary" aria-hidden="true" />
                {!live && (
                  <span className="text-sm font-medium text-muted-foreground">Planned</span>
                )}
              </div>
              <h3 className="mt-4 text-lg font-semibold">{title}</h3>
              <p className="mt-2 max-w-xl leading-relaxed text-muted-foreground">{description}</p>
              {live && (
                <Link
                  href="/tenders"
                  className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
                >
                  Search the catalog
                </Link>
              )}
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
          <h2 className="font-semibold">TenderPilot resources</h2>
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
