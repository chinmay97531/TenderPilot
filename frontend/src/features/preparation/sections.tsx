import { Save } from 'lucide-react';
import Link from 'next/link';
import type { FormEvent } from 'react';
import type { Citation, Dashboard, Document, Task } from './schema';

export const display = (value: string) => value.replaceAll('_', ' ');
const india = new Intl.DateTimeFormat('en-IN', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Kolkata',
});
export const dateTime = (value: string) => india.format(new Date(value)) + ' IST';
export const money = (value: string | null) => (value === null ? 'Unknown' : 'INR ' + value);
export const readinessLabels: Record<string, string> = {
  preparation_not_started: 'Preparation not started',
  preparation_in_progress: 'Preparation in progress',
  mandatory_items_incomplete: 'Mandatory items incomplete',
  verification_required: 'Verification required',
  eligibility_reassessment_required: 'Eligibility reassessment required',
  checklist_completed: 'Preparation checklist completed',
  deadline_passed: 'Tender deadline passed',
  archived: 'Archived workspace',
};

export function Sources({
  root,
  sources,
  showQuote = false,
}: {
  root: string;
  sources: Citation[];
  showQuote?: boolean;
}) {
  return (
    <div className="space-y-1">
      {sources
        .filter(
          (item) =>
            item.url.startsWith(root + '/documents/') ||
            (root.startsWith('/tenders/') &&
              item.url.startsWith('/development' + root + '/documents/')),
        )
        .map((item, index) => (
          <Link
            key={item.url + index}
            href={
              root.startsWith('/tenders/')
                ? item.url.replace(/^\/development(?=\/tenders\/)/, '')
                : item.url
            }
            className="block text-sm text-primary underline"
          >
            {item.title} · Page {item.page}
            <span
              className={showQuote ? 'block text-sm text-foreground' : 'hidden text-sm print:block'}
              aria-hidden={!showQuote}
            >
              “{item.quote}”
            </span>
          </Link>
        ))}
    </div>
  );
}

export function Financial({ value, root }: { value: Dashboard['finance']; root: string }) {
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">Financial preparation</h2>
      <dl className="grid gap-2 sm:grid-cols-3">
        <div>
          <dt>Known upfront expenses</dt>
          <dd>{money(value.upfront_expenses_inr)}</dd>
        </div>
        <div>
          <dt>Known refundable deposits</dt>
          <dd>{money(value.upfront_refundable_inr)}</dd>
        </div>
        <div>
          <dt>Working capital estimate</dt>
          <dd>{money(value.working_capital_inr)}</dd>
        </div>
      </dl>
      {(value.conditional > 0 || value.unknown > 0) && (
        <p>
          {value.conditional} conditional · {value.unknown} with unknown or conflicting terms
        </p>
      )}
      {value.obligations.length === 0 && (
        <p>No financial obligations are recorded in the reviewed requirements.</p>
      )}
      <ul className="space-y-3">
        {value.obligations.map((item, index) => (
          <li key={item.task_id + index} className="rounded-xl border border-border/70 p-3">
            <p className="font-medium">
              {item.name} · {money(item.amount_inr)}
            </p>
            <p>
              {display(item.stage)} · {display(item.treatment)}
              {item.exempt ? ' · Waived or not applicable' : ''}
            </p>
            {item.treatment_note && <p>{item.treatment_note}</p>}
            <Sources root={root} sources={item.citations} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Timeline({
  milestones,
  root,
  evaluatedAt,
}: {
  milestones: Dashboard['plan']['milestones'];
  evaluatedAt: string;
  root: string;
}) {
  return (
    <section className="glass space-y-3 p-5">
      <h2 className="text-xl font-semibold">Preparation timeline</h2>
      {milestones.length === 0 && <p>No confirmed dates or personal reminders.</p>}
      <ol className="space-y-2">
        {[...milestones]
          .sort((a, b) => Date.parse(a.at) - Date.parse(b.at))
          .map((entry) => (
            <li key={entry.id} className="border-l-2 border-border pl-3">
              <p>
                {entry.title} · {entry.official ? 'Official' : 'Personal reminder'}
              </p>
              <time dateTime={entry.at}>{dateTime(entry.at)}</time>
              {Date.parse(entry.at) <= Date.parse(evaluatedAt) && <span> · Passed</span>}
              <Sources root={root} sources={entry.citations} />
            </li>
          ))}
      </ol>
    </section>
  );
}

const statuses = ['not_started', 'in_progress', 'prepared', 'needs_verification', 'blocked'];
export type Edit = (payload: Record<string, unknown>) => void;
function formData(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return new FormData(event.currentTarget);
}

export function TaskEditor({
  item,
  root,
  editable,
  pending,
  save,
  prerequisites = [],
}: {
  item: Task;
  root: string;
  editable: boolean;
  pending: boolean;
  save: Edit;
  prerequisites?: string[];
}) {
  const superseded = item.change === 'superseded';
  return (
    <li className="rounded-xl border border-border/70 p-4" aria-label={item.title}>
      <h3 className="font-semibold">{item.title}</h3>
      <p className="text-sm">
        {item.requirement_id ? display(item.classification) : 'Custom task'} ·{' '}
        {display(item.category)} · {display(item.status)}
        {item.change !== 'unchanged' && ' · ' + display(item.change)}
      </p>
      {item.description && <p>{item.description}</p>}
      {!superseded && <p>{item.next_action}</p>}
      {item.exemption && <p>Applied exemption · {item.exemption}</p>}
      {prerequisites.length > 0 && <p>Prerequisites · {prerequisites.join(', ')}</p>}
      <ul>
        {item.blockers.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      <Sources root={root} sources={item.citations} />
      {editable && !superseded && !['exempt', 'not_applicable'].includes(item.status) ? (
        <form
          className="mt-3 grid gap-2 sm:grid-cols-[auto_1fr_auto]"
          onSubmit={(event) => {
            const data = formData(event);
            save({
              operation: 'task',
              task_id: item.id,
              status: data.get('status'),
              notes: data.get('notes'),
            });
          }}
        >
          <label>
            Status for {item.title}
            <select name="status" defaultValue={item.state} className="control block w-full">
              {statuses.map((state) => (
                <option key={state} value={state}>
                  {display(state)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Notes for {item.title}
            <textarea
              name="notes"
              defaultValue={item.notes}
              maxLength={1000}
              rows={2}
              className="control block w-full"
            />
          </label>
          <button className="control self-end" disabled={pending}>
            <Save size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Save task
          </button>
        </form>
      ) : (
        item.notes && <p className="whitespace-pre-wrap">{item.notes}</p>
      )}
    </li>
  );
}

export function DocumentEditor({
  entry,
  editable,
  pending,
  save,
  related = [],
}: {
  entry: Document;
  editable: boolean;
  pending: boolean;
  save: Edit;
  related?: string[];
}) {
  return (
    <li className="rounded-xl border border-border/70 p-4" aria-label={entry.title}>
      <h3 className="font-semibold">{entry.title}</h3>
      <p>
        {entry.spec.financial_year &&
          `FY ${entry.spec.financial_year}–${entry.spec.financial_year + 1} · `}
        {display(entry.availability)} · {display(entry.status)}
        {entry.self_checked ? ' · Self-checked' : ' · Check pending'}
      </p>
      {entry.expiry && <p>Expires {entry.expiry}</p>}
      {related.length > 0 && <p>Checklist tasks · {related.join(', ')}</p>}
      {editable ? (
        <form
          className="mt-3 space-y-2"
          onSubmit={(event) => {
            const data = formData(event);
            save({
              operation: 'document',
              document_id: entry.id,
              availability: data.get('availability'),
              status: data.get('status'),
              expiry: data.get('expiry') || null,
              notes: data.get('notes'),
              self_checked: data.get('checked') === 'on',
            });
          }}
        >
          <div className="grid gap-2 sm:grid-cols-3">
            <label>
              Availability
              <select
                name="availability"
                defaultValue={entry.availability}
                className="control block w-full"
              >
                <option value="unknown">Unknown</option>
                <option value="missing">Missing</option>
                <option value="available">Available</option>
              </select>
            </label>
            <label>
              Preparation status
              <select name="status" defaultValue={entry.status} className="control block w-full">
                {statuses.slice(0, 3).map((state) => (
                  <option key={state} value={state}>
                    {display(state)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Expiry date{entry.spec.expiry_required ? ' (needed)' : ''}
              <input
                name="expiry"
                type="date"
                defaultValue={entry.expiry ?? ''}
                className="control block w-full"
              />
            </label>
          </div>
          <label className="block">
            Document notes
            <textarea
              name="notes"
              defaultValue={entry.notes}
              maxLength={1000}
              rows={2}
              className="control block w-full"
            />
          </label>
          <label className="block">
            <input name="checked" type="checkbox" defaultChecked={entry.self_checked} /> I checked
            this evidence
          </label>
          <button className="control" disabled={pending}>
            <Save size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Save document
          </button>
        </form>
      ) : (
        entry.notes && <p className="whitespace-pre-wrap">{entry.notes}</p>
      )}
    </li>
  );
}
