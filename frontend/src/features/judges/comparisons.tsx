'use client';

import { ListFilter } from 'lucide-react';
import { useState } from 'react';
import { snapshot } from './snapshot';

const { dispatch, runs } = snapshot;
const times = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

function Choices({
  label,
  options,
  selected,
  onSelect,
}: {
  label: string;
  options: readonly string[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="inline-flex flex-wrap rounded-xl border border-border bg-card p-1"
    >
      {options.map((option, index) => (
        <button
          key={option}
          type="button"
          aria-pressed={index === selected}
          className="min-h-11 min-w-11 cursor-pointer rounded-lg px-2 text-sm font-semibold text-muted-foreground hover:bg-muted aria-pressed:bg-muted aria-pressed:text-primary sm:px-3"
          onClick={() => onSelect(index)}
        >
          <ListFilter size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
          {option}
        </button>
      ))}
    </div>
  );
}

function Bar({
  name,
  value,
  fraction,
  accent,
}: {
  name: string;
  value: string;
  fraction: number;
  accent: boolean;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap justify-between gap-x-2 text-sm">
        <span>{name}</span>
        <b className="font-semibold tabular-nums">{value}</b>
      </div>
      <div aria-hidden className="h-2.5 overflow-hidden rounded-full bg-muted">
        <div
          className={
            accent
              ? 'h-full rounded-full bg-primary'
              : 'h-full rounded-full bg-slate-500 dark:bg-slate-400'
          }
          style={{ width: fraction * 100 + '%' }}
        />
      </div>
    </div>
  );
}

export function DispatchChart() {
  const [index, setIndex] = useState(dispatch.length - 1);
  const { size, before, after } = dispatch[index];
  const delta = 100 * (1 - after.p95 / before.p95);
  const max = Math.max(before.p95, after.p95);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold tracking-tight">Alert dispatch</h2>
        <Choices
          label="Synthetic notices"
          selected={index}
          onSelect={setIndex}
          options={dispatch.map((row) => row.size / 1000 + 'k')}
        />
      </div>
      <div aria-live="polite" aria-atomic="true" className="mt-4 space-y-4">
        <p className="flex flex-wrap items-baseline gap-x-2">
          <strong className="text-4xl font-semibold tracking-tight text-primary tabular-nums">
            {Math.abs(delta).toFixed(1)}%
          </strong>
          <span className="text-sm font-medium">
            {' '}
            {delta >= 0 ? 'lower' : 'higher'} P95 at {times.format(size)} notices
          </span>
        </p>
        <Bar
          name="Before"
          value={times.format(before.p95) + ' ms'}
          fraction={before.p95 / max}
          accent={false}
        />
        <Bar
          name="Batched queries"
          value={times.format(after.p95) + ' ms'}
          fraction={after.p95 / max}
          accent
        />
        <p className="text-sm tabular-nums">
          SQL calls per dispatch · {before.sql.min}–{before.sql.max} to {after.sql.min}–
          {after.sql.max}
        </p>
        <p className="text-xs leading-5 text-muted-foreground">
          Local synthetic data · {before.samples} runs before, {after.samples} after
          <br />
          15 Dec 2026 · 8c66fc4 vs. working changes
        </p>
      </div>
    </>
  );
}

export function EffortChart() {
  const [index, setIndex] = useState(0);
  const efforts = ['low', 'medium', 'high'];
  const shown = runs.filter((run) => run.effort === efforts[index]);
  const max = Math.max(...runs.map((run) => run.seconds));
  return (
    <>
      <Choices
        label="Codex reasoning effort"
        selected={index}
        onSelect={setIndex}
        options={efforts.map((e) => e[0].toUpperCase() + e.slice(1))}
      />
      <div aria-live="polite" aria-atomic="true" className="my-4 space-y-3">
        <p className="sr-only">{efforts[index]} effort</p>
        {shown.map((run, i) => (
          <Bar
            key={run.model}
            name={run.model}
            value={run.seconds + ' s · ' + run.passed + ' tests passed'}
            fraction={run.seconds / max}
            accent={i === 0}
          />
        ))}
      </div>
      <p className="text-sm leading-6 text-muted-foreground">
        {runs.length} runs on the same guide, isolation and SQL tasks. Times cover shell activity.
        One run per setting is too few to rank speed.
      </p>
    </>
  );
}
