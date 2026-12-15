import type { Dashboard, historicalPlan } from './schema';
import { dateTime, display, money, Sources } from './sections';

type Previous = ReturnType<typeof historicalPlan.parse>;
type Entry = Previous['plan']['tasks'][number];

function active(tasks: Entry[]) {
  return new Map(
    tasks
      .filter((task) => task.requirement_id && task.change !== 'superseded')
      .map((task) => [task.id, task]),
  );
}

function terms(task: Entry | undefined, plan: Pick<Previous['plan'], 'documents' | 'obligations'>) {
  if (!task) return 'Absent from this checklist';
  return [
    task.description,
    display(task.classification),
    ...plan.documents.filter((doc) => task.document_ids.includes(doc.id)).map((doc) => doc.title),
    ...plan.obligations
      .filter((term) => term.task_id === task.id)
      .map((term) => term.name + ' · ' + money(term.amount_inr)),
  ].join(' · ');
}

function Clauses({ entry, root, label }: { entry?: Entry; root: string; label: string }) {
  if (!entry) return null;
  return (
    <details>
      <summary className="cursor-pointer text-primary">
        {label} · Review {entry.revision ?? 'unknown'}
      </summary>
      {entry.citations.map((source, i) => (
        <div key={i} className="mb-2">
          <Sources root={root} sources={[source]} showQuote />
          {source.url.includes('/documents/') && (
            <p className="text-xs break-all">
              Document version {source.url.split('?')[0].split('/').pop()}
            </p>
          )}
        </div>
      ))}
      {!entry.citations.length && <p>Check the source manually.</p>}
    </details>
  );
}

const columns = ['Requirement', 'Previous', 'Updated', 'Impact', 'Evidence'];
const cell =
  'block p-2 before:block before:font-medium before:content-[attr(data-label)] xl:table-cell xl:align-top xl:before:hidden';
export function RevisionComparison({
  previous,
  current,
  root,
}: {
  previous: Previous;
  current: Dashboard;
  root: string;
}) {
  const before = active(previous.plan.tasks);
  const after = active(current.tasks);
  const changes = [...new Set([...before.keys(), ...after.keys()])].filter(
    (id) => before.get(id)?.material !== after.get(id)?.material,
  );
  const deadlineChanged = previous.plan.deadline !== current.plan.deadline;
  return (
    <section className="my-4 space-y-3 text-sm" aria-label="Revision comparison">
      <h3 className="font-semibold">
        Checklist v{previous.version} → v{current.version} · Review required
      </h3>
      <p>
        Eligibility at each assessment · {display(previous.plan.assessment_status)} →{' '}
        {display(current.plan.assessment_status)}
      </p>
      {current.stale && (
        <p>Current evidence needs reassessment before you rely on this comparison.</p>
      )}
      {!changes.length && !deadlineChanged ? (
        <p>No recorded requirement or deadline differences. Check for unreviewed amendments.</p>
      ) : (
        <table className="block w-full table-fixed text-left wrap-anywhere xl:table">
          <caption className="sr-only">Changes between reconciled preparation versions</caption>
          <thead className="sr-only xl:not-sr-only xl:table-header-group">
            <tr>
              {columns.map((name) => (
                <th className="p-2" key={name} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="block xl:table-row-group">
            {deadlineChanged && (
              <tr className="block border-t border-border xl:table-row">
                <th scope="row" className={cell}>
                  Submission deadline
                </th>
                <td className={cell} data-label="Previous">
                  {previous.plan.deadline ? dateTime(previous.plan.deadline) : 'Unknown'}
                </td>
                <td className={cell} data-label="Updated">
                  {current.plan.deadline ? dateTime(current.plan.deadline) : 'Unknown'}
                </td>
                <td className={cell} data-label="Impact">
                  Recheck submission time and adjust reminders.
                </td>
                <td className={cell} data-label="Evidence">
                  Tender metadata. Confirm the date in the official notice.
                </td>
              </tr>
            )}
            {changes.map((id) => {
              const old = before.get(id);
              const next = after.get(id);
              return (
                <tr className="block border-t border-border xl:table-row" key={id}>
                  <th scope="row" className={cell}>
                    {next?.title ?? old?.title}
                  </th>
                  <td className={cell} data-label="Previous">
                    {terms(old, previous.plan)}
                  </td>
                  <td className={cell} data-label="Updated">
                    {terms(next, {
                      documents: current.plan.documents,
                      obligations: current.finance.obligations,
                    })}
                  </td>
                  <td className={cell} data-label="Impact">
                    <p>
                      {!old ? 'Added' : !next ? 'Superseded' : 'Recheck task'} ·{' '}
                      {display(old?.eligibility_status ?? 'unknown')} →{' '}
                      {display(next?.eligibility_status ?? 'unknown')}
                    </p>
                    {next?.next_action ?? 'Verify removal before dropping the task.'}
                  </td>
                  <td className={cell} data-label="Evidence">
                    <Clauses entry={old} label="Previous" root={root} />
                    <Clauses entry={next} label="Updated" root={root} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p className="text-muted-foreground">
        A changed deadline, profile outcome or source can trigger a recheck even if the wording is
        unchanged.
      </p>
    </section>
  );
}
