import type { Metadata } from 'next';
import Link from 'next/link';
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Braces,
  ChartNoAxesCombined,
  CirclePlay,
  ClipboardList,
  Database,
  FileSearch,
  FlaskConical,
  GitPullRequest,
  Layers,
  Monitor,
  PackageCheck,
  Search,
  Server,
  Workflow,
} from 'lucide-react';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { BrandLogo } from '@/components/ui/brand-logo';
import { buttonClass } from '@/components/ui/button';
import { DispatchChart, EffortChart } from '@/features/judges/comparisons';
import { snapshot } from '@/features/judges/snapshot';

export const metadata: Metadata = {
  title: 'Judge dashboard | TenderPilot',
  description:
    'Explore a real tender, compare bidder profiles and inspect reproducible engineering evidence.',
};

const evidence =
  'https://github.com/chinmay97531/TenderPilot/blob/81071861da1204fabae1dc9c3a711bfb4724394c/docs/competition/';
const { pilot } = snapshot;
const studyDate = new Date(snapshot.date).toLocaleDateString('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
});
const steps = [
  ['Understand', Search, 'Notice freshness', 'freshness.md'],
  ['Plan', ClipboardList, 'Bidder workflow', '../decisions/006-bidder-workflow.md'],
  ['Build', Braces, 'Rule engine', '../architecture/eligibility-engine.md'],
  ['Test', FlaskConical, 'Offline checks', 'evaluation/README.md'],
  ['Review', GitPullRequest, 'Failure cases', 'debugging-case-studies.md'],
  ['Document', BookOpen, 'Model study', 'model-evaluation.md'],
  ['Ship', PackageCheck, 'Release checks', 'release-verification.md'],
  ['Automate', Workflow, 'CI workflows', 'automation.md'],
] as const;

function Source({ path, children }: { path: string; children: string }) {
  return (
    <a
      href={new URL(path, evidence).href}
      className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary underline-offset-4 hover:underline"
    >
      {children}
      <ArrowUpRight size={16} aria-hidden />
    </a>
  );
}

function Architecture() {
  return (
    <details className="glass px-5 py-2 sm:px-7">
      <summary className="cursor-pointer py-4 text-lg font-semibold tracking-tight">
        Architecture and reproduction
      </summary>
      <div className="space-y-5 pb-4">
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
          In the full app, TenderPilot checks document versions and ownership, retrieves matching
          passages and validates citations. Reviewed rules determine the assessment. The judge demos
          run entirely in the browser.
        </p>
        <ol aria-label="Application data flow" className="grid gap-2 sm:grid-cols-3">
          {(
            [
              [Monitor, 'Next.js', 'Bidder workspace'],
              [Server, 'FastAPI', 'Retrieval and rules'],
              [Database, 'PostgreSQL', 'Documents and pgvector'],
            ] as const
          ).map(([Icon, title, note], i) => (
            <li
              key={title}
              className="flex items-center gap-3 rounded-xl border border-border bg-card px-3 py-4"
            >
              <Icon size={20} className="shrink-0 text-primary" aria-hidden />
              <div className="flex-1 text-sm">
                <strong>{title}</strong>
                <br />
                {note}
              </div>
              {i < 2 && (
                <>
                  <ArrowRight size={16} aria-hidden className="hidden sm:block" />
                  <ArrowDown size={16} aria-hidden className="sm:hidden" />
                </>
              )}
            </li>
          ))}
        </ol>
        <p className="text-sm">
          Valkey coordinates background work. Celery workers process document jobs in persistent
          deployments.
        </p>
        <p className="text-sm">
          From the repository root after setup, check the study, run the synthetic evaluation and
          repeat the benchmark separately. The last two commands need Docker.
        </p>
        <pre className="rounded-xl bg-muted p-4 text-sm whitespace-pre-wrap">
          <code>{'make model-eval-offline\nmake evaluate\nmake benchmark'}</code>
        </pre>
        <div className="flex flex-wrap gap-x-6">
          <Source path="architecture.md">System diagrams</Source>
          <Source path="performance.md#reproduce">Benchmark setup</Source>
          <Source path="automation.md">Verification commands</Source>
        </div>
      </div>
    </details>
  );
}

export default function Judges() {
  return (
    <>
      <header className="shell flex flex-wrap items-center justify-between gap-2 py-5">
        <Link href="/" prefetch={false}>
          <BrandLogo />
          <span className="sr-only"> home</span>
        </Link>
        <nav aria-label="Judge shortcuts" className="hidden items-center gap-6 md:flex">
          <a
            href="#measurements"
            className="inline-flex min-h-11 items-center text-sm font-medium hover:text-primary"
          >
            Results
          </a>
          <a
            href="#lifecycle"
            className="inline-flex min-h-11 items-center text-sm font-medium hover:text-primary"
          >
            Lifecycle
          </a>
          <Source path="evidence-pack.md">Evidence Pack</Source>
        </nav>
        <ThemeToggle />
      </header>
      <main id="main-content" className="shell space-y-10 pt-6 pb-16 sm:space-y-14 sm:pt-12">
        <div className="grid items-center gap-8 lg:grid-cols-[1.15fr_1fr] lg:gap-14">
          <section>
            <p className="mb-4 flex items-center gap-2 text-sm font-semibold text-primary">
              <Layers size={18} aria-hidden /> Judge dashboard
            </p>
            <h1 className="max-w-xl text-4xl leading-[1.08] font-semibold tracking-[-0.045em] text-balance sm:text-6xl lg:text-[4rem]">
              Can I bid for <span className="text-primary">this tender?</span>
            </h1>
            <p className="mt-5 max-w-lg text-lg leading-relaxed text-muted-foreground">
              TenderPilot helps Indian suppliers compare their business with tender requirements,
              check the original clauses and prepare missing proof.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link href="/real" prefetch={false} className={buttonClass('primary', 'min-h-12')}>
                Try interactive demo <ArrowRight size={17} aria-hidden />
              </Link>
              <Link href="/demo" prefetch={false} className={buttonClass('secondary', 'min-h-12')}>
                Simulate an amendment
              </Link>
            </div>
            <p className="mt-3 text-sm leading-6 text-muted-foreground">
              Explore a real historical notice or try the fictional amendment tour. Both work
              without sign-in or API keys.
            </p>
            <a
              href={evidence + 'demo/assets/tour.mp4'}
              className="mt-2 inline-flex min-h-11 items-center gap-2 text-sm font-medium text-primary underline-offset-4 hover:underline"
            >
              <CirclePlay size={18} aria-hidden /> Captioned walkthrough · 3 min
            </a>
          </section>
          <section className="glass px-5 pt-5 pb-2 sm:px-8 sm:pt-7 sm:pb-3">
            <DispatchChart />
            <Source path="performance.md#controlled-dispatch-study">Inspect the SQL changes</Source>
          </section>
        </div>
        <section id="measurements">
          <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              What the tests showed
            </h2>
            <p className="text-sm text-muted-foreground">Local measurements · Offline providers</p>
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            <article className="glass flex flex-col items-start px-5 pt-6 pb-3 sm:px-7">
              <h3 className="mb-4 flex items-center gap-2 text-xl font-semibold tracking-tight">
                <FileSearch aria-hidden size={21} className="shrink-0 text-primary" /> Real tender
                pilot
              </h3>
              <p className="text-sm leading-6 text-muted-foreground">
                {pilot.date} · {pilot.revision} + local changes
                <br />
                {pilot.documents} IIT PDFs · {pilot.pages.toLocaleString('en-IN')} pages. The
                offline assistant ran {pilot.questions} draft questions on {pilot.queried} PDFs.{' '}
                {pilot.scans} required OCR.
              </p>
              <dl className="my-5 grid w-full grid-cols-2 gap-4 border-y border-border py-5 text-sm">
                {[
                  ['Citations found on the stated page', pilot.verified, pilot.citations],
                  ['Draft excerpts in the top five results', pilot.matches, pilot.candidates],
                ].map(([name, count, total]) => (
                  <div key={name} className="flex flex-col-reverse gap-2">
                    <dt className="text-muted-foreground">{name}</dt>
                    <dd className="text-3xl font-semibold tracking-tight tabular-nums">
                      {count}
                      <span className="text-xl font-normal text-muted-foreground"> / {total}</span>
                    </dd>
                  </div>
                ))}
              </dl>
              <p className="mb-3 text-sm leading-6">
                Page matches show where a quote came from. A reviewer still needs to confirm which
                clauses answer each question.
              </p>
              <div className="mt-auto">
                <Source path="evaluation/README.md">Check the review procedure</Source>
              </div>
            </article>
            <article className="glass flex flex-col items-start px-5 pt-6 pb-3 sm:px-7">
              <h3 className="mb-4 flex items-center gap-2 text-xl font-semibold tracking-tight">
                <ChartNoAxesCombined size={21} className="shrink-0 text-primary" aria-hidden />{' '}
                Codex effort trials
              </h3>
              <p className="mb-3 text-sm text-muted-foreground">
                {studyDate} · {snapshot.revision} + study changes
              </p>
              <div className="mb-3 w-full">
                <EffortChart />
              </div>
              <div className="mt-auto">
                <Source path="model-evaluation.md">Read the model study</Source>
              </div>
            </article>
          </div>
        </section>
        <section id="lifecycle">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-x-4">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              Building with Codex
            </h2>
            <Source path="lifecycle-matrix.md">Trace the decisions</Source>
          </div>
          <ol
            aria-label="Codex lifecycle"
            className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8"
          >
            {steps.map(([stage, Icon, label, path], i) => (
              <li key={stage}>
                <a
                  href={new URL(path, evidence).href}
                  className="block h-full rounded-xl border border-border bg-card/75 p-3 hover:border-primary"
                >
                  <div className="mb-3 flex items-center justify-between">
                    <Icon aria-hidden size={18} className="text-primary" />
                    <span className="font-mono text-xs text-muted-foreground" aria-hidden>
                      0{i + 1}
                    </span>
                  </div>
                  <span className="block text-sm font-semibold ">{stage}</span>
                  <span className="text-xs text-muted-foreground">{label}</span>
                </a>
              </li>
            ))}
          </ol>
          <div className="mt-3 flex flex-wrap gap-x-5">
            <Source path="evidence-pack.md">Codex Evidence Pack</Source>
            <Source path="codex-sessions.md">Session records</Source>
            <Source path="evaluation/model-trials.json">Trial receipts</Source>
          </div>
        </section>
        <Architecture />
      </main>
    </>
  );
}
