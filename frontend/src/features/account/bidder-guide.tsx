'use client';

import { ArrowRight } from 'lucide-react';
import { useState } from 'react';

const terms = {
  EMD: 'Earnest money deposit, a bid security. Check amount, payment date, refund terms and proof for any exemption.',
  PBG: 'Performance bank guarantee, security a buyer may ask for after award.',
  BOQ: 'Bill of quantities, the item and quantity schedule used for pricing.',
  Corrigendum: 'An official amendment. Check the latest version before submitting.',
  'Technical bid': 'The evidence that your offer meets the specifications and bidder conditions.',
  'Financial bid':
    'Your prices and commercial offer. Follow the buyer’s instructions on keeping these separate.',
  Turnover:
    'Sales revenue over the stated period. Use the financial years and averaging method in the clause.',
  'OEM authorization':
    'Permission from the original equipment manufacturer to supply its products.',
};

export function BidderGlossary() {
  return (
    <details className="space-y-2 text-sm">
      <summary className="cursor-pointer font-medium text-primary">Tender terms explained</summary>
      <dl className="grid gap-3 sm:grid-cols-2">
        {Object.entries(terms).map(([key, meaning]) => (
          <div key={key}>
            <dt className="font-semibold">{key}</dt>
            <dd className="text-muted-foreground">{meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

const outcomes: Record<string, string> = {
  potentially_eligible: 'Potentially eligible, subject to verification',
  requirements_not_met: 'Requirements not satisfied',
  more_information_required: 'Insufficient information',
  manual_review_required: 'Manual review required',
};

export function outcomeTitle(overall: string, stale: boolean) {
  if (stale) return 'Assessment needs review';
  return outcomes[overall] ?? 'Assessment unavailable';
}

const situations = [
  [
    'I am new to government tenders',
    'Choose a product or service category and location to get recommendations.',
    8,
  ],
  [
    'I am an individual exploring opportunities',
    'Check whether individuals can bid. Leave business details unknown where appropriate.',
    1,
  ],
  [
    'I recently started my business',
    'Record the establishment date so you can compare it with the required operating period.',
    2,
  ],
  [
    'I have no government tender experience',
    'Enter zero for government contracts if accurate. Check whether private work counts.',
    6,
  ],
  [
    'My turnover is limited',
    'Enter available annual figures. An unknown year is different from a zero.',
    5,
  ],
  [
    'I am an MSME',
    'Check Udyam status and supporting proof. Only a cited exemption can relax a condition.',
    3,
  ],
  [
    'I am a recognized startup',
    'Check DPIIT recognition and proof against each tender’s exemption terms.',
    3,
  ],
  [
    'I am completing registration',
    'Choose the current registration stage and check the buyer’s cut-off date.',
    2,
  ],
] as const;

export function BidderGuide({ go, disabled }: { go: (step: number) => void; disabled: boolean }) {
  const [selected, setSelected] = useState<number[]>([]);
  return (
    <details className="glass workspace-panel space-y-3 text-sm">
      <summary className="cursor-pointer font-semibold">
        New to bidding? Choose a starting point
      </summary>
      <p>Optional tips for this visit. Selections leave your profile and eligibility unchanged.</p>
      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="sr-only">What applies to you?</legend>
        {situations.map(([name, advice, step], index) => (
          <div key={name}>
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-1"
                checked={selected.includes(index)}
                onChange={(event) =>
                  setSelected(
                    event.target.checked
                      ? [...selected, index]
                      : selected.filter((i) => i !== index),
                  )
                }
              />
              {name}
            </label>
            {selected.includes(index) && (
              <div className="mt-1 ml-5">
                <p className="text-muted-foreground">{advice}</p>
                <button
                  type="button"
                  disabled={disabled}
                  className="text-primary underline"
                  onClick={() => go(step)}
                >
                  <ArrowRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Go to step {step}
                </button>
              </div>
            )}
          </div>
        ))}
      </fieldset>
      <BidderGlossary />
    </details>
  );
}

export const operators: Record<string, string> = {
  gte: 'At least',
  gt: 'More than',
  lte: 'At most',
  lt: 'Less than',
  equals: 'Equal to',
  not_equals: 'Different from',
  between: 'Within the stated range',
  in: 'One of',
  contains: 'Includes',
  exists: 'Must be present',
  valid_on_date: 'Valid on the required date',
  manual: 'Check manually',
  all_of: 'All conditions',
  any_of: 'Any alternative',
  conditional: 'If applicable',
};
