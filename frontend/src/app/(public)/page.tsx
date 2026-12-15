import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import Link from 'next/link';
import { Suspense } from 'react';
import { ArrowRight, Play, ChartNoAxesCombined } from 'lucide-react';
import { demoDisabled } from '@/lib/development-auth';
import { buttonClass } from '@/components/ui/button';
import Image from 'next/image';
import { MarketPanel } from '@/features/tenders/market-panel';
import { readPulse } from '@/features/tenders/pulse';

const steps = [
  ['Discover', 'Search by buyer, location or deadline. Save a tender to track it.', '/tenders'],
  [
    'Understand',
    'Ask AI about eligibility and required documents. Check citations against the original notice.',
    '/assistant',
  ],
  [
    'Apply',
    'Prepare your checklist here. Submit your bid on the official procurement portal.',
    '/about#resources',
  ],
];
const questions = [
  [
    'Which sources are supported?',
    'The public catalog includes Government e Marketplace (GeM) notices. Check the issuer’s listing for the latest changes and deadlines.',
  ],
  [
    'Can I bid for the first time?',
    'Each buyer sets its own rules. Check the experience, turnover and exemption clauses before you decide.',
  ],
  [
    'Can AI confirm eligibility?',
    'AI can explain clauses and highlight gaps. The buyer makes the final eligibility decision.',
  ],
  [
    'Where do I submit my bid?',
    'Open the official source from the tender page. TenderPilot is independent and does not submit bids or represent a government agency.',
  ],
];
async function Preview() {
  return <MarketPanel pulse={await readPulse()} />;
}
function Explore() {
  return (
    <Link className={buttonClass('primary', 'min-h-12 px-6')} href="/tenders">
      Explore Tenders <ArrowRight size={17} aria-hidden />
    </Link>
  );
}
export default async function Home() {
  if (!demoDisabled()) redirect('/development');
  const jar = await cookies();
  if (jar.has('tp_access') || jar.has('tp_refresh')) redirect('/account/continue');
  return (
    <>
      <main id="main-content" className="landing mesh">
        <div className="shell">
          <section className="hero">
            <h1 className="mx-auto max-w-[24ch]! max-sm:text-[min(9vw,2.6rem)]!">
              Find tenders. Check eligibility. <span>Prepare your bid.</span>
            </h1>
            <p>Check the clauses that matter before you bid on Indian government tenders.</p>
            <div className="flex flex-wrap justify-center gap-3">
              <Explore />
              <Link className={buttonClass('glass', 'min-h-12')} href="/demo">
                <Play size={16} aria-hidden /> Try Live Demo
              </Link>
            </div>
          </section>
          <section className="preview-frame">
            <header>
              <h2>
                <ChartNoAxesCombined size={19} aria-hidden /> Procurement overview
              </h2>
              <Link className="text-sm text-primary" href="/account/dashboard">
                My workspace <ArrowRight size={15} aria-hidden />
              </Link>
            </header>
            <Suspense
              fallback={
                <div className="skeleton min-h-96" role="status">
                  <span className="sr-only">Loading catalog</span>
                </div>
              }
            >
              <Preview />
            </Suspense>
          </section>
          <section id="how-it-works" className="landing-section">
            <h2>How it works</h2>
            <ol className="grid gap-4 md:grid-cols-3">
              {steps.map(([title, copy, href], i) => (
                <li key={title} className="glass interactive p-6">
                  <Link href={href}>
                    <span className="text-sm text-primary">0{i + 1}</span>
                    <h3 className="my-3 flex items-center justify-between text-xl font-semibold">
                      {title}
                      <ArrowRight size={18} />
                    </h3>
                    <p>{copy}</p>
                  </Link>
                </li>
              ))}
            </ol>
          </section>
          <section className="landing-section max-w-3xl">
            <h2>Common questions</h2>
            {questions.map(([title, copy]) => (
              <details className="border-b border-border py-4" key={title}>
                <summary className="cursor-pointer font-medium">{title}</summary>
                <p className="pt-3">{copy}</p>
              </details>
            ))}
          </section>
          <section className="landing-section text-center">
            <h2>Find your next tender</h2>
            <Explore />
          </section>
        </div>
      </main>
      <footer className="shell flex flex-wrap items-center justify-between gap-4 py-10 text-sm">
        <Image
          src="/brand/tenderpilot-india.png"
          alt="TenderPilot India"
          width={144}
          height={144}
          className="rounded-xl"
        />
        <p className="text-muted-foreground">Independent platform · No government affiliation</p>
        <Link href="/about">About TenderPilot</Link>
        <Link href="/sign-in">Sign in</Link>
      </footer>
    </>
  );
}
