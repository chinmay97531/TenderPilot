import Link from 'next/link';
import { ArrowLeft, ArrowUpRight } from 'lucide-react';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { snapshot } from '@/features/judges/snapshot';
import { Ledger } from './ledger';
import s from './proof.module.css';

export const metadata = { title: 'Engineering evidence · TenderPilot' };
const pack = 'https://github.com/chinmay97531/TenderPilot/blob/afd46fd/docs/competition/';
export default function Engineering() {
  const { pilot, dispatch, trials } = snapshot;
  const load = dispatch[2];
  return (
    <main className={s.page} id="main-content">
      <header>
        <Link href="/judge">
          <ArrowLeft aria-hidden size={16} />
          Judge experience
        </Link>
        <ThemeToggle />
      </header>
      <div className={s.title}>
        <div>
          <small>TenderPilot / Codex</small>
          <h1>Engineering evidence</h1>
          <p>
            22 December 2026 · Lifecycle archive{' '}
            <a href="https://github.com/chinmay97531/TenderPilot/commit/afd46fd">afd46fd</a>
          </p>
        </div>
        <pre aria-hidden>
          {'  [PDF]   ──┐\n  [TEXT]  ──┼──▶  [RETRIEVE]  ──▶  [CITE]\n  [PAGE]  ──┘'}
        </pre>
      </div>
      <Ledger />
      <div className={s.grid}>
        <section>
          <small>Controlled benchmark</small>
          <h2>Alert dispatch</h2>
          <p>50,000 synthetic notices · {load.after.samples} samples per run</p>
          {(['before', 'after'] as const).map((k) => (
            <div className={s.bar} key={k}>
              <span>
                {k} · {load[k].p95} ms P95
              </span>
              <div style={{ width: (100 * load[k].p95) / load.before.p95 + '%' }} />
            </div>
          ))}
          <p>
            SQL calls fell from {load.before.sql.min}–{load.before.sql.max} to {load.after.sql.min}–
            {load.after.sql.max}. Machine and workload affect timing.
          </p>
          <a href={pack + 'performance.md'}>
            Reproduce benchmark <ArrowUpRight aria-hidden size={16} />
          </a>
        </section>
        <section>
          <small>Runtime evaluation</small>
          <h2>Document evidence</h2>
          <p>
            {pilot.documents} public PDFs · {pilot.pages.toLocaleString('en-IN')} pages
          </p>
          <strong>
            {pilot.verified} / {pilot.citations} passages traced
          </strong>
          <p>
            {pilot.queried} text documents, {pilot.scans} requiring OCR. Retrieval found{' '}
            {pilot.matches} of {pilot.candidates} machine-selected references. Page matches alone
            cannot establish answer quality. Human review pending.
          </p>
          <a href={pack + 'evaluation/README.md'}>
            Read field study <ArrowUpRight aria-hidden size={16} />
          </a>
        </section>
      </div>
      <section>
        <small>Software development experiment</small>
        <h2>Model and effort comparison</h2>
        <p>
          One isolated run per setting on the same eight engineering tasks. Citation refers to a
          code exercise. Rows based on 9494fd0 are local follow-up runs.
        </p>
        <div className={s.scroll} tabIndex={0} role="region" aria-label="Model results">
          <table>
            <thead>
              <tr>
                {['Model', 'Effort', 'Checks', 'Citation', 'Elapsed', 'Baseline'].map((v) => (
                  <th scope="col" key={v}>
                    {v}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {trials.map((t) => (
                <tr key={t.model + t.effort}>
                  <th scope="row">{t.model}</th>
                  <td>{t.effort}</td>
                  <td>
                    {t.passed}/{t.total}
                  </td>
                  <td>{t.citation}</td>
                  <td>{t.seconds} s</td>
                  <td>{t.batch}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          No human corrections recorded. Timings overlap and cannot rank models reliably. Token use
          and cost unavailable.
        </p>
        <a href={pack + 'execution.md'}>
          Original study and methodology <ArrowUpRight aria-hidden size={16} />
        </a>
      </section>
      <footer>
        <a href={pack + 'evidence-pack.md'}>Evidence Pack ↗</a>
        <Link href="/judges">Judge dashboard</Link>
        <Link href="/">TenderPilot</Link>
      </footer>
    </main>
  );
}
