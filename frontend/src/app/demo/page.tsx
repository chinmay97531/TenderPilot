'use client';

import {
  MessageCircle,
  Users,
  ArrowLeft,
  ArrowRight,
  RotateCcw,
  FileText,
  ChevronRight,
} from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { AssistantMark, BrandLogo } from '@/components/ui/brand-logo';
import { Dialog } from '@/components/ui/dialog';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { BidderGlossary, outcomeTitle } from '@/features/account/bidder-guide';
import samples from './samples.json';

const { personas, tenders } = samples;
const stages = ['Bidder', 'Discover', 'Ask', 'Assess', 'Prepare', 'Review'];
function label(key: string) {
  return key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase());
}

type Notice = (typeof tenders)[number];
function Source({ notice, page }: { notice: Notice; page: number }) {
  const [heading, ...lines] = notice.pages[page - 1];
  const name = page === 3 ? 'Corrigendum 01 · Page 1' : 'Notice v1 · Page ' + page;
  return (
    <Dialog
      title={name}
      trigger={
        <>
          <FileText size={16} aria-hidden />
          {page === 3 ? 'Open corrigendum' : 'Open page ' + page}
        </>
      }
    >
      <article className="space-y-4 rounded-lg border border-border bg-card p-5">
        <p className="text-sm text-muted-foreground">{notice.title} · Sample document</p>
        <h3 className="font-semibold">{heading}</h3>
        {lines.map((line) => (
          <p key={line}>{line}</p>
        ))}
      </article>
    </Dialog>
  );
}
function Questions({ notice }: { notice: Notice }) {
  const [page, setPage] = useState<number>();
  return (
    <div className="space-y-5">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <AssistantMark /> Simulated AI · Choose a question to see the source text
      </p>
      <div className="flex flex-wrap gap-2">
        {['What is the EMD?', 'What GST proof do I need?', 'What is the bid deadline?'].map(
          (question, i) => {
            const source = [2, 1, 0][i];
            return (
              <Button
                key={question}
                aria-pressed={page === source}
                className="aria-pressed:border-primary"
                onClick={() => setPage(source)}
                leadingIcon={MessageCircle}
              >
                {question}
              </Button>
            );
          },
        )}
      </div>
      <div aria-live="polite" className="space-y-3">
        {page === 0 && (
          <p>
            No deadline appears in these pages. Check the issuer’s current listing before you plan a
            submission.
          </p>
        )}
        {page ? (
          <>
            <blockquote className="border-l-2 border-primary pl-4">
              {notice.pages[page - 1].slice(1, page === 1 ? 2 : undefined).join(' ')}
            </blockquote>
            <Source notice={notice} page={page} />
          </>
        ) : null}
      </div>
      <details>
        <summary className="cursor-pointer font-medium">New to bidding?</summary>
        <p className="mt-2 text-muted-foreground">
          An earnest money deposit (EMD) is bid security. Here, only an eligible micro or small
          enterprise with current Udyam proof can claim the stated waiver. A startup label alone is
          insufficient. GST refers to goods and services tax.
        </p>
      </details>
      <BidderGlossary />
    </div>
  );
}

function Tour({ reset }: { reset: () => void }) {
  const [stage, go] = useState(0);
  const [person, selectPerson] = useState(0);
  const [lot, selectLot] = useState(0);
  const [done, check] = useState<string[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const bidder = personas[person];
  const notice = tenders[lot];
  const before = notice.before[person];
  const revised = stage === 5;
  const assessment = revised ? notice.after[person] : before;
  const next = ['', '', 'Can I bid?', 'Generate checklist', 'Simulate corrigendum'];
  const titles = [
    'Choose a sample bidder',
    'Two supply opportunities',
    notice.title,
    'Can I bid for this tender?',
    'Your preparation checklist',
    'A new declaration is required',
  ];
  useEffect(() => {
    if (stage > 0) {
      window.scrollTo(0, 0);
      heading.current?.focus({ preventScroll: true });
    }
  }, [stage]);
  return (
    <main id="main-content" className="mx-auto max-w-5xl px-4 pt-6 pb-16 sm:pt-14">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <p className="text-sm font-semibold text-primary">
          Step {stage + 1} of {stages.length} · {stages[stage]}
        </p>
        <Button leadingIcon={RotateCcw} onClick={reset}>
          Reset demo
        </Button>
      </div>
      <div className="mb-6 flex gap-1.5" aria-hidden>
        {stages.map((s, i) => (
          <span
            key={s}
            className={'h-1 flex-1 rounded ' + (i <= stage ? 'bg-primary' : 'bg-border')}
          />
        ))}
      </div>
      <h1
        ref={heading}
        tabIndex={-1}
        className="text-3xl font-semibold tracking-tight outline-none sm:text-4xl"
      >
        {titles[stage]}
      </h1>
      <p className="mt-3 mb-6 text-muted-foreground">
        {stage === 0
          ? 'Follow a bid from the first question to a last-minute change. No sign-in needed.'
          : bidder.title + ' · ' + bidder.details}
      </p>
      {stage === 0 && (
        <div className="grid gap-4 md:grid-cols-3">
          {personas.map(({ title, details }, i) => (
            <button
              key={title}
              className="glass interactive flex flex-col gap-3 p-5 text-left hover:border-primary"
              onClick={() => {
                selectPerson(i);
                go(1);
              }}
            >
              <span className="text-xl font-semibold">{title}</span>
              <span className="text-sm text-muted-foreground">{details}</span>
              <span className="mt-auto flex items-center gap-2 pt-4 font-medium text-primary">
                Discover tenders <ArrowRight size={16} aria-hidden />
              </span>
            </button>
          ))}
        </div>
      )}
      {stage === 1 && (
        <div className="grid gap-4 sm:grid-cols-2">
          {tenders.map((t, i) => (
            <section className="glass space-y-4 p-5" key={t.title}>
              <h2 className="text-xl font-semibold">{t.title}</h2>
              <p>{t.pages[0][2]}</p>
              <p className="text-sm text-muted-foreground">
                {t.pages[1][1]} <br />
                Deposit check · {label(t.before[person].findings[1].status)}
              </p>
              <Button
                trailingIcon={ChevronRight}
                variant="primary"
                onClick={() => {
                  if (i !== lot) check([]);
                  selectLot(i);
                  go(2);
                }}
              >
                Open {t.title}
              </Button>
            </section>
          ))}
        </div>
      )}
      {stage >= 2 && (
        <section className="glass space-y-5 p-5 sm:p-7">
          {stage === 2 ? (
            <Questions notice={notice} />
          ) : (
            <p className="text-sm font-semibold text-primary">
              {notice.title} · {revised ? 'Corrigendum 01' : 'Notice v1'}
            </p>
          )}
          {stage === 3 && (
            <>
              <h2 className="text-xl font-semibold">{outcomeTitle(assessment.overall, false)}</h2>
              <p className="text-sm text-muted-foreground">
                Precomputed by TenderPilot’s eligibility engine, including deposit readiness. The
                buyer makes the final decision.
              </p>
              {assessment.findings.map((f) => (
                <article
                  className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4"
                  key={f.title}
                >
                  <div className="min-w-0 flex-auto basis-80 space-y-1">
                    <h3 className="font-semibold">
                      {f.title} · {label(f.status)}
                    </h3>
                    <p className="text-sm">
                      {f.explanation} {f.action}
                    </p>
                  </div>
                  <Source notice={notice} page={f.page} />
                </article>
              ))}
            </>
          )}
          {revised && (
            <>
              <p className="text-sm text-muted-foreground">
                Previous result · {outcomeTitle(before.overall, false)}
              </p>
              <h2 className="text-xl font-semibold">
                Updated result · {outcomeTitle(assessment.overall, false)}
              </h2>
              <p>
                {notice.pages[2][1]} Review the new clause even if you already meet the earlier
                requirements.
              </p>
              <Source notice={notice} page={3} />
            </>
          )}
          {stage >= 4 && (
            <fieldset>
              <legend className="mb-2 font-semibold">
                {revised ? 'Revised checklist' : 'Evidence to prepare'} · {done.length}/
                {assessment.tasks.length}
              </legend>
              {assessment.tasks.map((task) => (
                <label
                  className="flex min-h-12 cursor-pointer items-center gap-3 border-t border-border py-2"
                  key={task}
                >
                  <input
                    className="size-5 shrink-0"
                    type="checkbox"
                    checked={done.includes(task)}
                    onChange={(event) =>
                      check(event.target.checked ? [...done, task] : done.filter((t) => t !== task))
                    }
                  />
                  <span>
                    {!before.tasks.includes(task) && (
                      <strong className="text-primary">New · </strong>
                    )}
                    {task}
                  </span>
                </label>
              ))}
              <p className="mt-3 text-sm text-muted-foreground">
                {revised
                  ? 'Existing checks are preserved. Verify the new declaration before submitting.'
                  : 'A corrigendum is an official change to the notice. Mark a document ready, then simulate a change.'}
              </p>
            </fieldset>
          )}
          <div className="flex flex-wrap gap-3">
            {revised ? (
              <Button variant="primary" onClick={reset} leadingIcon={Users}>
                Try another bidder
              </Button>
            ) : (
              <Button variant="primary" trailingIcon={ArrowRight} onClick={() => go(stage + 1)}>
                {next[stage]}
              </Button>
            )}
            {!revised && (
              <Button onClick={() => go(stage - 1)} leadingIcon={ArrowLeft}>
                Back to {stages[stage - 1].toLowerCase()}
              </Button>
            )}
          </div>
        </section>
      )}
      <p className="mt-6 text-sm text-muted-foreground">
        Synthetic data · Simulated AI · Progress clears on reload or after 15 minutes.
      </p>
    </main>
  );
}

export default function Demo() {
  const [session, restart] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => restart((s) => s + 1), 15 * 60 * 1000);
    return () => window.clearTimeout(timer);
  }, [session]);
  return (
    <>
      <header className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-5">
        <Link href="/" prefetch={false}>
          <BrandLogo />
          <span className="sr-only"> home</span>
        </Link>
        <span className="rounded-full border border-border bg-card px-3 py-2 text-sm font-semibold text-primary">
          Demo · Sample data
        </span>
        <Link href="/judges" className="py-3 text-sm font-medium text-primary">
          Judge dashboard
        </Link>
        <ThemeToggle />
      </header>
      <Tour
        key={session}
        reset={() => {
          restart((s) => s + 1);
          window.scrollTo(0, 0);
        }}
      />
    </>
  );
}
