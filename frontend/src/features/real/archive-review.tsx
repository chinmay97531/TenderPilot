'use client';

import { useState } from 'react';
import {
  ArrowUpRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Download,
  FileClock,
  RotateCcw,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  assess,
  fieldLabels,
  profiles,
  sourcePage,
  tenders,
  type Profile,
  type Tender,
} from './engine';

const money = (n: number) => '₹' + n.toLocaleString('en-IN');
const custom = profiles.find((p) => p.id === 'custom')!;
const tones = {
  Met: 'text-success',
  Unmet: 'text-destructive',
  Review: 'text-warning',
  Unknown: 'text-muted-foreground',
};

function Source({ url, label }: { url: string; label: string }) {
  return (
    <a
      className="inline-flex min-h-11 items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
      href={url}
      target="_blank"
      rel="noreferrer"
    >
      {label}
      <ArrowUpRight aria-hidden size={15} />
      <span className="sr-only"> (new tab)</span>
    </a>
  );
}

function Declarations({
  tender,
  value,
  update,
}: {
  tender: Tender;
  value: Profile;
  update: (p: Profile) => void;
}) {
  return (
    <fieldset className="space-y-4 border-t border-border pt-4 text-sm">
      <legend className="font-semibold">Your declarations</legend>
      <p className="text-muted-foreground">
        Use sample figures. Changes clear checklist progress. Nothing is saved or sent.
      </p>
      <label className="block">
        Business category
        <select
          className="control mt-1"
          value={value.category}
          onChange={(e) => update({ ...value, category: e.target.value as Profile['category'] })}
        >
          {['Standard', 'MSME', 'Startup', 'NSIC'].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>
      {tender.fields.map((key) => (
        <label className="block" key={key}>
          {fieldLabels[key]}
          {key === 'turnover' || key === 'staff' ? (
            <input
              type="number"
              min="0"
              max={Number.MAX_SAFE_INTEGER}
              step="1"
              inputMode="numeric"
              className="control mt-1 invalid:border-destructive"
              placeholder="Unknown"
              value={value[key] ?? ''}
              onChange={(e) =>
                update({ ...value, [key]: e.target.value === '' ? null : e.target.valueAsNumber })
              }
            />
          ) : (
            <select
              className="control mt-1"
              value={String(value[key])}
              onChange={(e) =>
                update({
                  ...value,
                  [key]: e.target.value === 'null' ? null : e.target.value === 'true',
                })
              }
            >
              <option value="null">Unknown</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          )}
        </label>
      ))}
    </fieldset>
  );
}

function Review({ tender }: { tender: Tender }) {
  const [profileId, choose] = useState(profiles[0].id);
  const [draft, edit] = useState(custom);
  const [done, check] = useState<string[]>([]);
  const [question, ask] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState(false);
  const options = profiles.map((p) => (p.id === custom.id ? draft : p));
  const selected = options.find((p) => p.id === profileId)!;
  const result = assess(tender, selected);
  const answer = tender.questions[question];

  async function download() {
    setBusy(true);
    setFailure(false);
    try {
      const { report } = await import('./report');
      const url = URL.createObjectURL(await report(tender, selected, result, done));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'TenderPilot-' + tender.kind + '-' + profileId + '.pdf';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch {
      setFailure(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section
        aria-label="Tender details"
        className="glass mb-6 grid gap-4 px-5 py-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        {[
          ['Published', tender.published],
          ['Closed', tender.deadline],
          ['Estimated value', tender.valueLabel],
          ['Earnest money', tender.emdLabel],
        ].map(([label, value]) => (
          <div key={label}>
            <p className="text-sm text-muted-foreground">{label}</p>
            <p className="mt-1 font-semibold">{value}</p>
          </div>
        ))}
        <div className="col-span-full flex flex-wrap items-center justify-between gap-x-4 border-t border-border pt-2 text-sm">
          <span className="font-mono">{tender.id}</span>
          <Source url={tender.source} label="Original tender PDF" />
        </div>
      </section>
      <div className="grid items-start gap-6 lg:grid-cols-[21rem_1fr]">
        <div className="space-y-5">
          <section className="glass space-y-4 p-5">
            <h2 className="text-xl font-semibold">Compare profiles</h2>
            <p className="text-sm text-muted-foreground">
              Choose a bidder to see why the result changes. Switching resets preparation.
            </p>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-1">
              {options.map((p) => (
                <button
                  type="button"
                  key={p.id}
                  aria-pressed={selected.id === p.id}
                  className="rounded-xl border border-border px-4 py-3 text-left hover:border-primary aria-pressed:border-primary aria-pressed:bg-primary/10"
                  onClick={() => {
                    if (selected.id !== p.id) {
                      choose(p.id);
                      check([]);
                    }
                  }}
                >
                  <span className="flex items-center justify-between gap-2 font-medium">
                    {p.name}
                    {selected.id === p.id && (
                      <CheckCircle2 className="text-primary" size={18} aria-hidden />
                    )}
                  </span>
                  <span className="mt-1 block text-sm text-muted-foreground">
                    {assess(tender, p).status}
                  </span>
                </button>
              ))}
            </div>
            {selected.id === custom.id && (
              <Declarations
                tender={tender}
                value={draft}
                update={(value) => {
                  edit(value);
                  check([]);
                }}
              />
            )}
            <a href="#assessment" className="control w-full lg:hidden">
              View assessment
            </a>
          </section>
          <section className="glass p-5">
            <h2 className="flex items-center gap-2 font-semibold">
              <FileClock size={19} aria-hidden />
              Schedule changes
            </h2>
            <p className="mt-2 text-sm leading-6">{tender.amendment}</p>
            <Source
              label={
                tender.kind === 'composite' ? 'Open corrigendum · p. 1' : 'Check issuer archive'
              }
              url={tender.datesSource}
            />
          </section>
        </div>
        <div className="min-w-0 space-y-5">
          <section id="assessment" tabIndex={-1} className="glass scroll-mt-4 p-5 sm:p-7">
            <div aria-live="polite" aria-atomic="true">
              <p className="text-sm font-medium text-primary">
                {selected.name} · {selected.category}
              </p>
              <h2 className="my-2 text-2xl font-semibold tracking-tight">{result.status}</h2>
              <p className="text-sm">
                Processing fee {money(result.fee)} ·{' '}
                {result.checks.filter((c) => c.state === 'Met').length} of {result.checks.length}{' '}
                minimum checks met
              </p>
            </div>
            <p className="my-4 rounded-xl bg-muted p-4 text-sm leading-6">
              Single-contract screen based on declarations. Technical scoring, document verification
              and final qualification are separate issuer decisions.
            </p>
            {result.checks.map((c) => (
              <article key={c.title} className="border-t border-border py-3">
                <div className="flex flex-wrap items-center justify-between gap-x-3">
                  <h3 className="font-semibold">
                    {c.title} <span className={'ml-1 text-sm ' + tones[c.state]}>· {c.state}</span>
                  </h3>
                  <Source label={'PDF p. ' + c.page} url={sourcePage(tender, c.page)} />
                </div>
                <p className="text-sm leading-6 text-muted-foreground">{c.detail}</p>
              </article>
            ))}
            <h3 className="mt-3 font-semibold">Missing or unverified</h3>
            {result.missing.length ? (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                {result.missing.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm">
                No reported gaps. Verify every original before relying on this screen.
              </p>
            )}
          </section>
          <section className="glass space-y-4 p-5 sm:p-7">
            <h2 className="flex items-center gap-2 text-xl font-semibold">
              <BookOpen size={19} aria-hidden />
              Ask about this notice
            </h2>
            <label className="block text-sm">
              Choose a question for a prewritten answer
              <select
                className="control mt-2"
                value={question}
                onChange={(e) => ask(Number(e.target.value))}
              >
                {tender.questions.map((q, i) => (
                  <option key={q.question} value={i}>
                    {q.question}
                  </option>
                ))}
              </select>
            </label>
            <div
              className="rounded-xl border-l-4 border-primary bg-muted px-4 pt-4"
              aria-live="polite"
            >
              <p>{answer.answer}</p>
              <Source
                label={'Read answer source · p. ' + answer.page}
                url={sourcePage(tender, answer.page)}
              />
            </div>
            <p className="text-sm text-muted-foreground">
              Source links need internet access. If the PDF opens at the cover, go to the indicated
              page counted from the cover.
            </p>
          </section>
          <section className="glass p-5 sm:p-7">
            <h2 className="flex items-center gap-2 text-xl font-semibold">
              <ClipboardCheck aria-hidden size={19} />
              Bid preparation
            </h2>
            <p className="my-3 text-sm text-muted-foreground">
              Generated from the archived requirements. Ticking an item records progress only.
            </p>
            <progress
              className="w-full accent-primary"
              aria-label="Checklist progress"
              value={done.length}
              max={result.checklist.length}
            />
            <p role="status" className="mt-1 mb-3 text-sm">
              {done.length} of {result.checklist.length} prepared
            </p>
            {result.checklist.map((task) => (
              <div className="flex gap-3 border-t border-border text-sm" key={task.text}>
                <label className="flex min-h-12 flex-1 cursor-pointer items-center gap-3 py-2">
                  <input
                    type="checkbox"
                    className="size-5 shrink-0 accent-primary"
                    checked={done.includes(task.text)}
                    onChange={(e) =>
                      check(
                        e.target.checked
                          ? [...done, task.text]
                          : done.filter((t) => t !== task.text),
                      )
                    }
                  />
                  {task.text}
                </label>
                <Source url={sourcePage(tender, task.page)} label={'p. ' + task.page} />
              </div>
            ))}
            <Button
              variant="primary"
              className="mt-5 w-full"
              leadingIcon={Download}
              loading={busy}
              onClick={download}
            >
              Download PDF report
            </Button>
            {failure && (
              <p role="alert" className="mt-3">
                Report generation failed. Retry after reloading the page or use Print to save this
                review.
              </p>
            )}
          </section>
        </div>
      </div>
    </>
  );
}

export function ArchiveReview() {
  const [index, setIndex] = useState(0);
  const [session, restart] = useState(0);
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="min-w-0 flex-1 basis-64 text-sm font-medium">
          Select a real tender
          <select
            className="control mt-2"
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
          >
            {tenders.map((t, i) => (
              <option key={t.id} value={i}>
                {t.title}
              </option>
            ))}
          </select>
        </label>
        <Button
          leadingIcon={RotateCcw}
          onClick={() => {
            setIndex(0);
            restart((s) => s + 1);
          }}
        >
          Reset review
        </Button>
      </div>
      <Review key={index + '-' + session} tender={tenders[index]} />
    </>
  );
}
