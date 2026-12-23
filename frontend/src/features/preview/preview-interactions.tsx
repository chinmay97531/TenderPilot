'use client';

import { ArrowLeft, ArrowRight, RefreshCw, Upload, LayoutGrid } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/button';

const onboarding = [
  { title: 'Applicant type', values: ['Individual applicant', 'Registered business'] },
  {
    title: 'Sectors of interest',
    values: ['Technology services', 'Facilities and maintenance', 'Equipment supply'],
  },
  { title: 'Operating region', values: ['Western India', 'Northern India', 'Nationwide'] },
];

export function OnboardingPreview() {
  const [step, setStep] = useState(0);
  const [choices, setChoices] = useState<Record<number, string>>({});
  const active = onboarding[step];
  return (
    <section className="surface max-w-2xl space-y-5 p-6">
      <ol
        className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground"
        aria-label="Onboarding steps"
      >
        {onboarding.map(({ title }, index) => (
          <li
            key={title}
            aria-current={index === step ? 'step' : undefined}
            className={index === step ? 'font-semibold text-primary' : ''}
          >
            {index + 1}. {title}
            {index < step && ' · Complete'}
          </li>
        ))}
      </ol>
      {active ? (
        <>
          <fieldset className="space-y-2">
            <legend className="mb-2 text-lg font-semibold">{active.title}</legend>
            {active.values.map((value) => (
              <label key={value} className="surface flex min-h-11 items-center gap-2 px-3">
                <input
                  type="radio"
                  name="onboarding-choice"
                  value={value}
                  checked={choices[step] === value}
                  onChange={() => setChoices({ ...choices, [step]: value })}
                />
                {value}
              </label>
            ))}
          </fieldset>
          <div className="flex gap-2">
            {step > 0 && (
              <Button onClick={() => setStep(step - 1)} leadingIcon={ArrowLeft}>
                Back
              </Button>
            )}
            <Button
              variant="primary"
              disabled={!choices[step]}
              onClick={() => setStep(step + 1)}
              leadingIcon={ArrowRight}
            >
              Continue
            </Button>
          </div>
        </>
      ) : (
        <div>
          <h2 className="text-lg font-semibold" role="status">
            Example profile reviewed
          </h2>
          <ul className="my-3 list-inside list-disc text-muted-foreground">
            {Object.values(choices).map((choice) => (
              <li key={choice}>{choice}</li>
            ))}
          </ul>
          <p className="mb-3 text-sm text-muted-foreground">
            These selections stay in the prototype and clear when you leave.
          </p>
          <Button
            onClick={() => {
              setChoices({});
              setStep(0);
            }}
            leadingIcon={RefreshCw}
          >
            Start over
          </Button>
        </div>
      )}
    </section>
  );
}

const tasks = [
  'Review bidder declarations',
  'Verify bid security requirements',
  'Check the latest amendment',
];

export function ChecklistPreview() {
  const [done, setDone] = useState([tasks[0]]);
  return (
    <div className="surface space-y-4 p-5">
      <h2 className="text-lg font-semibold">Preparation checklist</h2>
      <p className="text-sm text-muted-foreground">
        {done.length} of {tasks.length} example tasks complete
      </p>
      <progress
        className="w-full accent-primary"
        value={done.length}
        max={tasks.length}
        aria-label="Example preparation progress"
      />
      {tasks.map((task) => (
        <label
          key={task}
          className="flex min-h-11 items-center gap-3 border-b border-border last:border-0"
        >
          <input
            type="checkbox"
            checked={done.includes(task)}
            onChange={(event) =>
              setDone(
                event.target.checked ? [...done, task] : done.filter((value) => value !== task),
              )
            }
          />
          {task}
        </label>
      ))}
    </div>
  );
}

const documents = [
  {
    title: 'Business Registration.pdf',
    category: 'Registration',
    expiration: 'No expiry listed',
    status: 'Reviewed',
  },
  {
    title: 'Tax Registration.pdf',
    category: 'Registration',
    expiration: 'No expiry listed',
    status: 'Pending review',
  },
  {
    title: 'Technical Certificate.pdf',
    category: 'Certificate',
    expiration: '15 Sep 2099',
    status: 'Needs verification',
  },
];

export function VaultPreview() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [grid, setGrid] = useState(false);
  const rows = documents.filter(
    (doc) =>
      doc.title.toLowerCase().includes(query.toLowerCase()) &&
      (!category || doc.category === category),
  );
  return (
    <section className="space-y-4">
      <div className="glass space-y-2 p-5">
        <h2 className="text-lg font-semibold">Add a document</h2>
        <p className="text-sm text-muted-foreground">
          File uploads, downloads, and deletion are unavailable in this prototype.
        </p>
        <Button disabled leadingIcon={Upload}>
          Choose a file
        </Button>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1 text-sm font-medium">
          <span>Find a sample document</span>
          <input
            className="control"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <label className="space-y-1 text-sm font-medium">
          <span>Category</span>
          <select
            className="control"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
          >
            <option value="">All categories</option>
            <option>Registration</option>
            <option>Certificate</option>
          </select>
        </label>
        <Button aria-pressed={grid} onClick={() => setGrid(!grid)} leadingIcon={LayoutGrid}>
          {grid ? 'Show list' : 'Show grid'}
        </Button>
      </div>
      {rows.length ? (
        <ul className={grid ? 'grid gap-3 sm:grid-cols-2' : 'surface divide-y divide-border'}>
          {rows.map(({ title, category, expiration, status }) => (
            <li key={title} className={'space-y-1 p-4 ' + (grid ? 'surface' : '')}>
              <p className="font-medium">{title}</p>
              <p className="text-sm text-muted-foreground">
                {category} · {expiration} · {status}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="surface p-5">No sample documents match these filters.</p>
      )}
    </section>
  );
}
