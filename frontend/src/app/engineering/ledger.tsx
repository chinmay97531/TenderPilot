'use client';
import { Workflow } from 'lucide-react';
import { useState } from 'react';
import { snapshot } from '@/features/judges/snapshot';
import s from './proof.module.css';

export function Ledger() {
  const [index, select] = useState(0);
  const row = snapshot.ledger[index];
  const fields = [
    ['Codex surface', 'Specialist · ' + row.role],
    ['Model', row.model === 'unknown' ? 'Unavailable' : row.model],
    ['Reasoning effort', row.effort === 'unknown' ? 'Unavailable' : row.effort],
    ['Recorded', row.recorded.slice(0, 10) + ' IST'],
  ];
  return (
    <section>
      <nav aria-label="Development lifecycle">
        {snapshot.ledger.map(({ id, stage }, i) => (
          <button key={id} aria-pressed={i === index} onClick={() => select(i)}>
            <Workflow size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            {stage}
          </button>
        ))}
      </nav>
      <div aria-live="polite">
        <h2>
          0{index + 1} · {row.stage}
        </h2>
        <p>{row.prompt}</p>
        <dl>
          {fields.map(([key, value]) => (
            <div key={key}>
              <dt>{key}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <div className={s.grid}>
          <div>
            <h3>Verification</h3>
            <p>{row.result}</p>
          </div>
          <div>
            <h3>Review decision</h3>
            <p>{row.review}</p>
          </div>
        </div>
        <details>
          <summary>Commands and source files</summary>
          {row.commands.map((c) => (
            <code key={c}>{c}</code>
          ))}
          {row.files.map((f) => (
            <a key={f} href={'https://github.com/chinmay97531/TenderPilot/blob/afd46fd/' + f}>
              {f} ↗
            </a>
          ))}
        </details>
        <p className="text-sm">
          Recorded on a local branch based on 8107186. Individual stage commits and separate human
          sign-off unavailable. Shipping covers local packaging.
        </p>
      </div>
    </section>
  );
}
