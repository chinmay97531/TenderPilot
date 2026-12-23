import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import Link from 'next/link';
import { Suspense } from 'react';
import {
  ArrowUpRight,
  Search,
  FileText,
  ScanText,
  ShieldCheck,
  Quote,
  ListChecks,
  Activity,
} from 'lucide-react';
import { demoDisabled } from '@/lib/development-auth';
import { Sectors } from '@/features/terminal/sectors';
import { readOverview } from '@/features/tenders/catalog-api';
import { Health } from '@/features/terminal/health';
import { Magnetic, Waves } from '@/features/terminal/motion';
import { Portrait } from '@/features/terminal/portrait';
import { snapshot } from '@/features/judges/snapshot';
import s from '@/features/terminal/terminal.module.css';

const steps = [
  [FileText, 'Read the notice', 'Open a tender and inspect its original terms.'],
  [ScanText, 'Extract terms', 'Find deposits, deadlines and mandatory proof.'],
  [ShieldCheck, 'Check fit', 'Compare your profile and flag unknowns.'],
  [Quote, 'Verify clauses', 'Follow each citation to its source page.'],
  [ListChecks, 'Prepare a bid', 'Track documents and revised conditions.'],
] as const;
async function Overview() {
  return <Health data={await readOverview().catch(() => undefined)} />;
}
export default async function Home() {
  if (!demoDisabled()) redirect('/development');
  const jar = await cookies();
  if (jar.has('tp_access') || jar.has('tp_refresh')) redirect('/account/continue');
  const run = snapshot.dispatch[2];
  return (
    <main id="main-content" className={s.main}>
      <section id="product" className={s.hero}>
        <Waves />
        <div className={s.wrap}>
          <div className={s.copy}>
            <div className={s.kicker}>
              <Activity size={17} aria-hidden />
              Procurement intelligence · India
            </div>
            <h1>
              From Opportunity to <span>Bid Readiness.</span>
            </h1>
            <p>
              Discover government tenders, understand complex requirements and prepare your next bid
              with evidence-grounded AI.
            </p>
            <div className={s.actions}>
              <Magnetic>Experience TenderPilot</Magnetic>
              <Link href="/tenders" className={s.secondary} prefetch={false}>
                <Search size={17} aria-hidden />
                Explore Tenders
              </Link>
            </div>
            <small>90-second walkthrough · No sign-in required</small>
          </div>
          <Portrait />
        </div>
      </section>
      <div className={s.wrap}>
        <Suspense fallback={<Health pending />}>
          <Overview />
        </Suspense>
        <Sectors />
        <section id="how-it-works" className={s.block}>
          <div className={s.sectionTitle}>
            <h2>How it works</h2>
            <Link href="/demo">
              Try Live Demo <ArrowUpRight size={16} aria-hidden />
            </Link>
          </div>
          <ol className={s.steps}>
            {steps.map(([Icon, title, copy], i) => (
              <li key={title}>
                <Icon aria-hidden />
                <small>0{i + 1}</small>
                <h3>{title}</h3>
                <p>{copy}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className={s.block}>
          <div className={s.sectionTitle}>
            <h2>Engineering evidence</h2>
            <Link href="/engineering">
              View ledger <ArrowUpRight size={16} aria-hidden />
            </Link>
          </div>
          <div className={s.proof}>
            <p>
              <strong>
                {run.before.p95} → {run.after.p95} ms
              </strong>
              Dispatch P95 · 50,000 test notices
            </p>
            <p>
              <strong>{snapshot.pilot.documents} PDFs</strong>
              {snapshot.pilot.scans} need OCR · Labels pending review
            </p>
            <p>
              <strong>{snapshot.runs.length} Codex runs</strong>13 checks passed per run ·{' '}
              {snapshot.date}
            </p>
          </div>
        </section>
        <section className={s.end}>
          <h2>Review an IIT Kanpur tender</h2>
          <p>Check a sample bidder against a real, closed notice.</p>
          <Magnetic>Launch interactive demo</Magnetic>
        </section>
        <footer className={s.footer}>
          <span>Independent platform · No government affiliation</span>
          <Link href="/about">About TenderPilot</Link>
          <Link href="/about#resources">Resources</Link>
          <Link href="/account/dashboard">My workspace</Link>
        </footer>
      </div>
    </main>
  );
}
