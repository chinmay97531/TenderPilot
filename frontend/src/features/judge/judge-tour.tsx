'use client';

import {
  FileText,
  ListFilter,
  MessageCircle,
  SkipForward,
  ArrowLeft,
  ArrowRight,
  Check,
  ClipboardList,
  Code2,
  Download,
  ExternalLink,
  FileSearch,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { Waves } from '@/features/terminal/motion';
import { useRef, useState } from 'react';
import Link from 'next/link';
import { BrandLogo } from '@/components/ui/brand-logo';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { assess, profiles, sourcePage, tenders, type Tender } from '@/features/real/engine';
import { snapshot } from '@/features/judges/snapshot';
import { discover, plan } from './scenario';
import s from './tour.module.css';

const stages = [
  ['Discover', Search, 'Find a tender'],
  ['Analyze', FileText, 'Read the requirements'],
  ['Qualify', ShieldCheck, 'Would you have qualified?'],
  ['Verify', FileSearch, 'Trace an answer to its source'],
  ['Prepare', ClipboardList, 'Build your bid file'],
  ['Engineering', Code2, 'Inspect the engineering evidence'],
] as const;
const initialQuery = 'Find maintenance tenders in Kanpur for a first-time bidder';

function Source({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={s.source}>
      {children} <ExternalLink size={14} aria-hidden />
    </a>
  );
}

function Archive({ tender, page }: { tender: Tender; page: number }) {
  const [embed, setEmbed] = useState(false);
  const source = sourcePage(tender, page);
  return (
    <article className={s.panel}>
      <div className={s.row}>
        <h3>Original notice</h3>
        <Source href={source}>Open PDF page {page}</Source>
      </div>
      {embed ? (
        <iframe
          key={source}
          src={source}
          referrerPolicy="no-referrer"
          title={'IIT Kanpur PDF page ' + page}
          className={s.frame}
        />
      ) : (
        <div className={s.paper}>
          <FileText size={34} aria-hidden />
          <small>{tender.buyer} / PDF</small>
          <strong>{tender.id}</strong>
          <p>{tender.title}</p>
          <b aria-live="polite">Page {page}</b>
        </div>
      )}
      <button className={s.secondary} onClick={() => setEmbed(!embed)}>
        <FileText size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
        {embed ? 'Close PDF' : 'Load PDF from IIT Kanpur'}
      </button>
      <p className={s.note}>
        Opening the original contacts IIT Kanpur. If embedding or page jumps fail, use the PDF link
        and count from the cover. Only page references are available.
      </p>
    </article>
  );
}

function Engineering() {
  const benchmark = snapshot.dispatch[2];
  return (
    <div className={s.grid}>
      <section className={s.panel}>
        <Code2 size={32} aria-hidden />
        <h3>Eight stages with Codex</h3>
        <p>Understand → Plan → Build → Test → Review → Document → Ship → Automate</p>
        <p>
          Inspect the model and effort records, human decisions, test commands and missing evidence
          for each stage.
        </p>
        <Link prefetch={false} href="/engineering" className={s.primary}>
          Engineering explorer <ArrowRight size={16} aria-hidden />
        </Link>
        <Source href="https://github.com/chinmay97531/TenderPilot">Repository on GitHub</Source>
      </section>
      <section className={s.panel}>
        <small>Controlled benchmark · 50,000 notices</small>
        <h3>Alert dispatch p95</h3>
        <strong className={s.metric}>
          {benchmark.before.p95} → {benchmark.after.p95} ms
        </strong>
        <p>
          {benchmark.after.samples} samples per run. Local measurements cannot predict hosted
          latency.
        </p>
        <p>
          {snapshot.runs.length} Codex trials each passed {snapshot.runs[0].passed} checks on the
          December 17 exercise. These tests do not measure AI answer quality.
        </p>
        <Link prefetch={false} href="/judges" className={s.source}>
          Compare trials and PDF results <ArrowRight size={16} aria-hidden />
        </Link>
      </section>
    </div>
  );
}

export function JudgeTour() {
  const [step, setStep] = useState(0);
  const [query, setQuery] = useState(initialQuery);
  const [tender, setTender] = useState(tenders[0]);
  const [profile, setProfile] = useState(profiles[0]);
  const [question, setQuestion] = useState(0);
  const [completed, setCompleted] = useState<Record<string, string[]>>({});
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const { matches, profile: inferred } = discover(query);
  const result = assess(tender, profile);
  const groups = plan(tender, result);
  const tasks = groups.flatMap((group) => group.tasks);
  const key = tender.id + '/' + profile.id;
  const done = completed[key] ?? [];
  const answer = tender.questions[question];
  const works = result.checks.find((c) => c.title === 'Similar works')!;
  const last = step === stages.length - 1;
  const selected = matches[0];

  function go(index: number, notice?: Tender) {
    if (step === 0 && index > 0 && index < 5 && selected) {
      const next = notice ?? selected.tender;
      if (next !== tender) setQuestion(0);
      setTender(next);
      if (inferred && (notice || next !== tender || query !== initialQuery)) setProfile(inferred);
    }
    setError(false);
    setStep(index);
    heading.current?.focus();
    heading.current?.scrollIntoView?.({ block: 'start' });
  }
  function replay() {
    setTender(tenders[0]);
    setProfile(profiles[0]);
    setQuery(initialQuery);
    setQuestion(0);
    setCompleted({});
    go(0);
  }
  async function download() {
    setBusy(true);
    setError(false);
    try {
      const { report } = await import('@/features/real/report');
      const blob = await report(tender, profile, { ...result, checklist: tasks }, done);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'TenderPilot-' + tender.kind + '-' + profile.id + '.pdf';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className={s.shell}>
      {step === 0 && <Waves />}
      <header className={s.row}>
        <Link href="/" prefetch={false}>
          <BrandLogo size={34} />
        </Link>
        <div className={s.tools}>
          <Link href="/demo" prefetch={false}>
            Fictional demo
          </Link>
          <ThemeToggle />
        </div>
      </header>
      <main id="main-content">
        <div className={s.row}>
          <div>
            <small>Judge experience · About 90 seconds</small>
            <h1>From notice to bid file</h1>
          </div>
          <button className={s.secondary} onClick={replay}>
            <RotateCcw size={16} aria-hidden />
            Replay
          </button>
        </div>
        <p className={s.note}>
          Closed IIT Kanpur notices · Sample bidders · Local checks with no live AI
        </p>
        <nav aria-label="Tour stages" className={s.track}>
          {stages.map(([name, Icon], index) => (
            <button
              key={name}
              aria-current={step === index ? 'step' : undefined}
              className={s.step}
              onClick={() => go(index)}
            >
              <Icon size={18} aria-hidden />
              {name}
            </button>
          ))}
        </nav>
        <div className={s.workspace}>
          <div className={s.row}>
            <h2 aria-live="polite" ref={heading} tabIndex={-1}>
              <span>0{step + 1} / 06</span>
              {stages[step][2]}
            </h2>
            {step > 0 && !last && <small>{tender.id}</small>}
          </div>
          {step === 0 && (
            <>
              <label className={s.search}>
                <Search size={22} aria-hidden />
                <input
                  type="search"
                  aria-label="Search the archive"
                  value={query}
                  maxLength={120}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <div className={s.tools}>
                {['Annual repairs', 'Residential maintenance', 'Show all'].map((label) => (
                  <button
                    className={s.chip}
                    key={label}
                    onClick={() => setQuery(label === 'Show all' ? '' : label)}
                  >
                    <ListFilter size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                    {label}
                  </button>
                ))}
              </div>
              <p role="status" className={s.note}>
                {matches.length} of {tenders.length} notices · Local keyword matches
                {inferred ? ' · Suggested profile: ' + inferred.name : ''}
              </p>
              <div className={s.grid}>
                {matches.map(({ tender: notice, hits }) => (
                  <button key={notice.id} className={s.notice} onClick={() => go(1, notice)}>
                    <span className={s.row}>
                      <small>{notice.buyer}</small>
                      <span className={s.closed}>Closed · Archive</span>
                    </span>
                    <strong>{notice.title}</strong>
                    <span>{notice.deadline}</span>
                    <span className={s.note}>
                      {hits.length ? 'Matched ' + hits.join(', ') : notice.id}
                    </span>
                    <span className={s.action}>
                      Analyze notice <ArrowRight size={16} aria-hidden />
                    </span>
                  </button>
                ))}
              </div>
              {!matches.length && (
                <p>
                  No match here. Try maintenance, explore the{' '}
                  <Link prefetch={false} href="/demo" className={s.source}>
                    water pump sample
                  </Link>{' '}
                  or use the{' '}
                  <Link prefetch={false} href="/tenders" className={s.source}>
                    live catalog
                  </Link>
                  .
                </p>
              )}
            </>
          )}
          {step === 1 && (
            <div className={s.grid}>
              <article className={s.panel}>
                <small className={s.success}>
                  <Check size={16} aria-hidden />
                  Archived analysis ready
                </small>
                <div className="ascii-flow" aria-hidden>
                  PDF ─── [ ░▒▓ ] ─── § ─── ✓
                </div>
                <h3>{tender.title}</h3>
                <p>
                  {tender.buyer} · {tender.valueLabel}
                </p>
                <p>Closed {tender.deadline}</p>
                <p>{tender.amendment}</p>
                <Source href={tender.datesSource}>
                  {tender.kind === 'civil' ? 'Issuer schedule' : 'Corrigendum 1'}
                </Source>
                <Source href={tender.source}>Original PDF</Source>
                <p className={s.note}>
                  Precomputed from selected clauses. No fresh extraction or issuer check runs here.
                </p>
              </article>
              <section className={s.panel}>
                <h3>Extracted conditions</h3>
                {[
                  ['Earnest money deposit', tender.emdLabel, tender.questions[0].page],
                  ['Annual turnover', tender.questions[2].answer, tender.questions[2].page],
                  ['Similar works', works.detail, works.page],
                  ['Required documents', result.checklist[2].text, result.checklist[2].page],
                ].map(([title, description, page]) => (
                  <div className={s.fact} key={title}>
                    <div className={s.row}>
                      <strong>{title}</strong>
                      <Source href={sourcePage(tender, Number(page))}>Page {page}</Source>
                    </div>
                    <p>{description}</p>
                  </div>
                ))}
              </section>
            </div>
          )}
          {step === 2 && (
            <>
              <div className={s.row}>
                <label className={s.tools}>
                  Sample bidder
                  <select
                    value={profile.id}
                    className="control"
                    onChange={(e) => setProfile(profiles.find((p) => p.id === e.target.value)!)}
                  >
                    {profiles
                      .filter((p) => p.id !== 'custom')
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                  </select>
                </label>
                <strong>
                  {result.status === 'Eligible' ? 'Selected minimums met' : result.status} ·
                  Historical screen
                </strong>
              </div>
              <p className={s.note}>
                Open a condition to inspect its basis. The issuer checks documents, technical
                scoring and final qualification. No result guarantees an award.
              </p>
              <div className={s.grid}>
                {result.checks.map((check) => (
                  <details key={check.title} className={s.check}>
                    <summary>
                      {check.title}
                      <b data-state={check.state}>{check.state}</b>
                    </summary>
                    <p>{check.detail}</p>
                    <Source href={sourcePage(tender, check.page)}>Page {check.page}</Source>
                  </details>
                ))}
              </div>
              <p>
                Human review required · {tender.questions.at(-1)?.answer}{' '}
                <Source href={sourcePage(tender, tender.questions.at(-1)!.page)}>
                  Scoring rules
                </Source>
              </p>
            </>
          )}
          {step === 3 && (
            <div className={s.grid}>
              <Archive tender={tender} page={answer.page} />
              <article className={s.panel}>
                <small>
                  <Sparkles size={16} aria-hidden />
                  Precomputed answer · Clause summary
                </small>
                <h3>{answer.question}</h3>
                <p>{answer.answer}</p>
                <Source href={sourcePage(tender, answer.page)}>Source · Page {answer.page}</Source>
                {tender.questions.map((q, i) => (
                  <button
                    key={q.question}
                    aria-pressed={i === question}
                    className={s.citation}
                    onClick={() => setQuestion(i)}
                  >
                    <MessageCircle
                      size={16}
                      strokeWidth={1.8}
                      aria-hidden
                      className="action-glyph"
                    />
                    {q.question}
                    <span aria-hidden>p. {q.page}</span>
                  </button>
                ))}
              </article>
            </div>
          )}
          {step === 4 && (
            <>
              <div className={s.row}>
                <span role="status">
                  {profile.name} · {done.length} of {tasks.length} ready
                </span>
                <button className={s.secondary} disabled={busy} onClick={download}>
                  <Download size={16} aria-hidden />
                  {busy ? 'Creating PDF…' : 'Export PDF'}
                </button>
              </div>
              {error && (
                <p role="alert">Export failed. Your checklist is still available on this page.</p>
              )}
              <p className={s.note}>
                Marks stay in this tour for each notice and bidder. They do not change
                qualification.
              </p>
              <div className={s.grid}>
                {groups.map((group) => (
                  <section key={group.group} className={s.panel}>
                    <h3>{group.group}</h3>
                    {group.tasks.map(({ text, page }) => (
                      <div key={text} className={s.task}>
                        <label>
                          <input
                            type="checkbox"
                            checked={done.includes(text)}
                            onChange={() =>
                              setCompleted({
                                ...completed,
                                [key]: done.includes(text)
                                  ? done.filter((item) => item !== text)
                                  : [...done, text],
                              })
                            }
                          />
                          {text}
                        </label>
                        <Source href={page ? sourcePage(tender, page) : tender.datesSource}>
                          {page ? 'p. ' + page : 'Dates'}
                        </Source>
                      </div>
                    ))}
                  </section>
                ))}
              </div>
            </>
          )}
          {last && <Engineering />}
          <footer className={s.row}>
            <button className={s.secondary} disabled={!step} onClick={() => go(step - 1)}>
              <ArrowLeft size={16} aria-hidden />
              Previous
            </button>
            {last ? (
              <Link prefetch={false} href="/tenders" className={s.primary}>
                Explore tenders <ArrowRight size={16} aria-hidden />
              </Link>
            ) : (
              <>
                <button className={s.skip} onClick={() => go(5)}>
                  <SkipForward size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Skip to end
                </button>
                <button
                  className={s.primary}
                  disabled={step === 0 && !matches.length}
                  onClick={() => go(step + 1)}
                >
                  Next <ArrowRight size={16} aria-hidden />
                </button>
              </>
            )}
          </footer>
        </div>
      </main>
    </div>
  );
}
