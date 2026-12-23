'use client';

import {
  Trash2,
  Archive,
  ArrowLeft,
  History,
  Plus,
  Save,
  ClipboardCheck,
  ClipboardList,
  Download,
  FileText,
  Printer,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import Link from 'next/link';
import { BrandLogo } from '@/components/ui/brand-logo';
import { RevisionComparison } from './revision-comparison';
import { useEffect, useState } from 'react';
import { AssistantError, assistantRequest, jsonRequest } from '@/features/assistant/client';
import {
  collection,
  dashboard,
  historicalPlan,
  versions,
  type Collection,
  type Dashboard,
  type Task,
} from './schema';
import {
  dateTime,
  display,
  DocumentEditor,
  Financial,
  readinessLabels,
  TaskEditor,
  Timeline,
} from './sections';

const filters: Record<string, (task: Task) => boolean> = {
  All: () => true,
  Mandatory: (task) => task.classification === 'mandatory',
  Incomplete: (task) => !['prepared', 'exempt', 'not_applicable'].includes(task.status),
  Blocked: (task) => task.status === 'blocked',
  Prepared: (task) => task.status === 'prepared',
  'Needs verification': (task) => task.status === 'needs_verification',
  'Exempt or conditional': (task) =>
    task.status === 'exempt' || task.classification === 'conditional',
};

function ProfileAndStatus({ value }: { value: Dashboard }) {
  return (
    <section className="glass tender-summary workspace-panel space-y-2">
      <h2 className="text-xl font-semibold">
        {readinessLabels[value.readiness.status] ?? display(value.readiness.status)}
      </h2>
      <p>
        {value.readiness.completed} of {value.readiness.mandatory} applicable mandatory tasks
        prepared
      </p>
      <progress
        className="onboarding-progress my-2"
        aria-label="Mandatory checklist progress"
        value={value.readiness.completed}
        max={value.readiness.mandatory || 1}
      />
      <p>
        Preparation progress is self-declared. Confirm the requirements and evidence before
        submitting a bid.
      </p>
      <dl className="grid gap-2 sm:grid-cols-2">
        <div>
          <dt>Business profile</dt>
          <dd>{value.plan.profile_name ?? display(value.plan.profile_structure)}</dd>
        </div>
        <div>
          <dt>Submission deadline</dt>
          <dd>
            {value.current_deadline ? dateTime(value.current_deadline) : 'Unconfirmed'}
            {value.plan.deadline &&
              value.current_deadline &&
              Date.parse(value.plan.deadline) !== Date.parse(value.current_deadline) && (
                <span className="block">Previous · {dateTime(value.plan.deadline)}</span>
              )}
          </dd>
        </div>
        <div>
          <dt>Eligibility assessment</dt>
          <dd>
            {display(value.plan.assessment_status)} · {dateTime(value.plan.assessed_at)}
          </dd>
        </div>
        <div>
          <dt>Requirement revision</dt>
          <dd>
            {value.revision} ·{' '}
            {value.plan.coverage_complete
              ? 'Complete review coverage'
              : 'Incomplete review coverage'}
          </dd>
        </div>
      </dl>
      {value.stale && (
        <p role="status">
          This workspace is stale. Run an assessment on the current tender and reconcile.
        </p>
      )}
      {value.readiness.blockers.length > 0 && (
        <ul className="list-disc space-y-1 pl-5">
          {value.readiness.blockers.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

function titles(value: Dashboard, ids: string[]) {
  return ids.map(
    (id) => value.tasks.find((task) => task.id === id)?.title ?? 'Superseded prerequisite',
  );
}

function Printable({ value, root }: { value: Dashboard; root: string }) {
  const [generated] = useState(() => new Date().toISOString());
  return (
    <div className="space-y-5 print:text-black">
      <div className="space-y-2">
        <BrandLogo size={36} className="print:text-black" />
        <p>
          {value.plan.title}
          {value.plan.reference ? ' · ' + value.plan.reference : ''}
        </p>
        <p>Generated {dateTime(generated)}. Personal preparation report.</p>
        <button className="control print:hidden" type="button" onClick={() => window.print()}>
          <Printer size={16} aria-hidden="true" className="mr-2 inline" /> Print or save as PDF
        </button>
      </div>
      <ProfileAndStatus value={value} />
      <section className="glass workspace-panel space-y-3">
        <h2 className="text-xl font-semibold">Checklist and cited evidence</h2>
        <ul className="space-y-3">
          {value.tasks
            .filter((item) => item.requirement_id)
            .map((item) => (
              <TaskEditor
                key={item.id}
                item={item}
                root={root}
                editable={false}
                pending={false}
                save={() => {}}
                prerequisites={titles(value, item.dependencies)}
              />
            ))}
        </ul>
      </section>
      <section className="glass workspace-panel space-y-3">
        <h2 className="text-xl font-semibold">Document register</h2>
        <ul className="space-y-2">
          {value.plan.documents.map((entry) => (
            <DocumentEditor
              key={entry.id}
              entry={entry}
              editable={false}
              pending={false}
              save={() => {}}
              related={titles(value, entry.task_ids)}
            />
          ))}
        </ul>
      </section>
      <Financial root={root} value={value.finance} />
      <Timeline root={root} milestones={value.plan.milestones} evaluatedAt={value.evaluated_at} />
      <section className="space-y-1">
        <h2 className="font-semibold">Document versions</h2>
        <ul>
          {value.plan.source_versions.map((version) => (
            <li key={version}>{version}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export function PreparationWorkspace({
  tender,
  reportId,
  catalog = false,
}: {
  tender: string;
  reportId?: string;
  catalog?: boolean;
}) {
  const root = (catalog ? '/tenders/' : '/development/tenders/') + tender;
  const base = catalog
    ? '/api/workspace' + root + '/preparation'
    : root + '/assistant/data/preparation';
  const eligibility = catalog ? root + '/preparation/eligibility' : root + '/eligibility';
  const [data, setData] = useState<Collection>();
  const [value, setValue] = useState<Dashboard | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [unauthorized, setUnauthorized] = useState(false);
  const [filter, setFilter] = useState('All');
  const [category, setCategory] = useState('');
  const [history, setHistory] = useState<{ version: number; captured_at: string }[]>([]);
  const [prior, setPrior] = useState<ReturnType<typeof historicalPlan.parse>>();

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      try {
        if (reportId) {
          const response = await assistantRequest(base, '/' + reportId, {
            signal: controller.signal,
          });
          const next = dashboard.parse(await response.json());
          if (!controller.signal.aborted) setValue(next);
        } else {
          const response = await assistantRequest(base, '', { signal: controller.signal });
          const list = collection.parse(await response.json());
          if (!controller.signal.aborted) {
            setData(list);
            setValue(list.active);
          }
        }
      } catch (reason) {
        if (!controller.signal.aborted) {
          if (reason instanceof AssistantError && reason.status === 401) setUnauthorized(true);
          else setError('Bid preparation could not be loaded.');
        }
      }
    };
    void load();
    return () => controller.abort();
  }, [base, reportId]);

  async function operate(fn: () => Promise<void>, message = '') {
    setPending(true);
    setError('');
    setNotice('');
    try {
      await fn();
      setNotice(message);
    } catch (reason) {
      if (reason instanceof AssistantError && reason.status === 401) setUnauthorized(true);
      else if (reason instanceof AssistantError && reason.status === 409) {
        setError(
          'Refresh the workspace. A change or a current eligibility assessment may be required.',
        );
      } else if (reason instanceof AssistantError && reason.status === 422) {
        setError(
          'Check required fields, prerequisite tasks, or the evidence availability before saving.',
        );
      } else setError('The preparation request could not be completed.');
    } finally {
      setPending(false);
    }
  }

  async function reloadCollection() {
    const response = await assistantRequest(base, '');
    const list = collection.parse(await response.json());
    setData(list);
    setValue(list.active);
    setHistory([]);
    setPrior(undefined);
  }

  function save(payload: Record<string, unknown>) {
    if (!value) return;
    void operate(
      async () => {
        const response = await assistantRequest(
          base,
          '/' + value.id,
          jsonRequest('PATCH', { version: value.version, ...payload }),
        );
        setValue(dashboard.parse(await response.json()));
        if (payload.operation === 'reconcile') {
          setHistory([]);
          setPrior(undefined);
        }
      },
      payload.operation === 'reconcile' ? 'Checklist reconciled.' : 'Preparation saved.',
    );
  }

  if (unauthorized) {
    return (
      <Link
        className="text-primary underline"
        href={'/account/login?next=' + encodeURIComponent(root + '/preparation')}
      >
        Sign in to prepare your bid
      </Link>
    );
  }
  if (!data && !value)
    return (
      <>
        {error ? (
          <ErrorState message={error} onRetry={() => location.reload()} />
        ) : (
          <LoadingState layout="bid-preparation" label="Loading bid preparation…" />
        )}
      </>
    );
  if (reportId && value) return <Printable root={root} value={value} />;

  const archived = value?.archived_at != null;
  const editable = !archived && value?.readiness.status !== 'deadline_passed';
  const tasks =
    value?.tasks.filter(
      (item) => (!category || item.category === category) && filters[filter](item),
    ) ?? [];
  const categories = [...new Set(value?.tasks.map((item) => item.category))];

  return (
    <div className="space-y-5">
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      {!value ? (
        <section className="glass workspace-panel space-y-3">
          <h2 className="text-xl font-semibold">Start preparing</h2>
          {data?.deadline_passed ? (
            <p>The tender deadline has passed.</p>
          ) : !data?.has_profile ? (
            <Link className="text-primary underline" href="/account/onboarding">
              Set up your business profile
            </Link>
          ) : data.can_start ? (
            <button
              className="control"
              disabled={pending}
              onClick={() =>
                void operate(async () => {
                  const response = await assistantRequest(base, '', jsonRequest('POST'));
                  setValue(dashboard.parse(await response.json()));
                })
              }
            >
              <ClipboardList size={16} aria-hidden="true" /> Prepare bid
            </button>
          ) : (
            <Link className="text-primary underline" href={eligibility}>
              Review your eligibility assessment
            </Link>
          )}
        </section>
      ) : (
        <>
          <ProfileAndStatus value={value} />
          <div className="glass flex flex-wrap items-center gap-2 p-2">
            <Link className="control" href={eligibility}>
              <ClipboardCheck size={16} aria-hidden="true" /> Review eligibility
            </Link>
            {!archived && value.stale && (
              <button
                className="control"
                disabled={pending}
                onClick={() => save({ operation: 'reconcile' })}
              >
                <RefreshCw size={16} aria-hidden="true" /> Reconcile checklist
              </button>
            )}
            {!archived && (
              <Link
                className="control"
                href={catalog ? '/assistant?tender=' + tender : root + '/assistant?prepare=1'}
              >
                <Sparkles size={16} aria-hidden="true" /> Ask about my preparation
              </Link>
            )}
            <Link className="control" href={root + '/preparation?report=' + value.id}>
              <FileText size={16} aria-hidden="true" /> Open printable report
            </Link>
            <a className="control" href={base + '/' + value.id + '/report'} download>
              <Download size={16} aria-hidden="true" /> Download preparation report
            </a>
            {archived ? (
              <button
                className="control"
                disabled={pending}
                onClick={() => {
                  if (
                    !window.confirm('Delete this archived workspace and its preparation history?')
                  )
                    return;
                  void operate(async () => {
                    await assistantRequest(base, '/' + value.id + '?version=' + value.version, {
                      method: 'DELETE',
                    });
                    await reloadCollection();
                  }, 'Archived workspace deleted.');
                }}
              >
                <Trash2 size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                Delete archived workspace
              </button>
            ) : (
              <button
                className="control"
                disabled={pending}
                onClick={() => save({ operation: 'archive' })}
              >
                <Archive size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                Archive workspace
              </button>
            )}
          </div>
          {archived && (
            <button
              className="control"
              disabled={pending}
              onClick={() => void operate(reloadCollection)}
            >
              <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              Return to active workspaces
            </button>
          )}
          <section className="glass space-y-2 p-5">
            <h2 className="text-xl font-semibold">What changed?</h2>
            <p className="text-sm text-muted-foreground">
              Compare against a saved checklist after reconciliation. Confirm changes against the
              official corrigendum.
            </p>
            <button
              className="control"
              disabled={pending}
              onClick={() =>
                void operate(async () => {
                  const response = await assistantRequest(base, '/' + value.id + '/history');
                  const snapshots = versions.parse(await response.json());
                  setHistory(snapshots);
                  if (snapshots.length === 0) setPrior(undefined);
                }, 'Reconciliation history loaded.')
              }
            >
              <History size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              Load reconciliation history
            </button>
            <ul>
              {history.map((snapshot) => (
                <li key={snapshot.version}>
                  <button
                    className="text-primary underline"
                    disabled={pending}
                    onClick={() =>
                      void operate(async () => {
                        const response = await assistantRequest(
                          base,
                          '/' + value.id + '/history?version=' + snapshot.version,
                        );
                        setPrior(historicalPlan.parse(await response.json()));
                      })
                    }
                  >
                    <History size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                    Workspace version {snapshot.version} · {dateTime(snapshot.captured_at)}
                  </button>
                </li>
              ))}
            </ul>
            {prior && (
              <div>
                <RevisionComparison previous={prior} current={value} root={root} />
                <h2 className="font-semibold">Previous checklist · Version {prior.version}</h2>
                <ul>
                  {prior.plan.tasks.map((item) => (
                    <li key={item.id}>
                      {item.title} · {display(item.state)}
                      {item.notes && ' · ' + item.notes}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
          {value.plan.first_time_bidder && (
            <details className="glass space-y-2 p-5">
              <summary className="font-semibold">First-time bidder guidance</summary>
              <p>
                Check the issuing authority’s submission instructions and seller registration
                requirements for this tender.
              </p>
              <p>
                Review which business registrations, financial records, prior work and technical
                evidence the notice asks for.
              </p>
              <p>
                Earnest money deposit (EMD) is bid security. Performance security may apply after
                award. The cited notice controls payment, refunds, and any exemptions.
              </p>
            </details>
          )}
          <section className="glass workspace-panel space-y-3">
            <h2 className="text-xl font-semibold">Preparation checklist</h2>
            <div className="flex flex-wrap gap-3">
              <label>
                Filter tasks{' '}
                <select
                  className="control"
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                >
                  {Object.keys(filters).map((key) => (
                    <option key={key}>{key}</option>
                  ))}
                </select>
              </label>
              <label>
                Category{' '}
                <select
                  className="control"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  <option value="">All categories</option>
                  {categories.map((item) => (
                    <option value={item} key={item}>
                      {display(item)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {tasks.length === 0 && <p>No tasks match these filters.</p>}
            <ul className="space-y-3">
              {tasks.map((item) => (
                <TaskEditor
                  key={item.id + item.material}
                  item={item}
                  root={root}
                  editable={editable}
                  pending={pending}
                  save={save}
                  prerequisites={titles(value, item.dependencies)}
                />
              ))}
            </ul>
            {editable && (
              <details>
                <summary>Add custom task</summary>
                <form
                  className="mt-2 grid gap-2 sm:grid-cols-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const form = new FormData(event.currentTarget);
                    save({
                      operation: 'custom',
                      title: form.get('title'),
                      description: form.get('description'),
                      dependencies: form.getAll('dependencies').filter(Boolean),
                    });
                  }}
                >
                  <label>
                    Custom task name
                    <input name="title" required maxLength={120} className="control block w-full" />
                  </label>
                  <label>
                    Description
                    <input name="description" maxLength={500} className="control block w-full" />
                  </label>
                  <label>
                    Prerequisite
                    <select name="dependencies" className="control block w-full">
                      <option value="">None</option>
                      {value.tasks
                        .filter((task) => task.change !== 'superseded')
                        .map((task) => (
                          <option key={task.id} value={task.id}>
                            {task.title}
                          </option>
                        ))}
                    </select>
                  </label>
                  <button className="control" disabled={pending}>
                    <Plus size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                    Create custom task
                  </button>
                </form>
              </details>
            )}
          </section>
          <section className="glass workspace-panel space-y-3">
            <h2 className="text-xl font-semibold">Document preparation register</h2>
            <p>
              Track availability and your own evidence checks. Keep bidder documents in your own
              records.
            </p>
            {value.plan.documents.length === 0 && (
              <p>No documents were specified in the reviewed checklist.</p>
            )}
            <ul className="space-y-3">
              {value.plan.documents.map((entry) => (
                <DocumentEditor
                  key={entry.id + entry.self_checked}
                  entry={entry}
                  pending={pending}
                  editable={editable}
                  save={save}
                  related={titles(value, entry.task_ids)}
                />
              ))}
            </ul>
          </section>
          <Financial root={root} value={value.finance} />
          {editable && (
            <form
              className="glass flex flex-wrap items-end gap-3 p-5"
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                save({ operation: 'estimate', working_capital_inr: form.get('estimate') || null });
              }}
            >
              <label>
                Working capital estimate (INR)
                <input
                  name="estimate"
                  type="number"
                  min="0"
                  step="0.01"
                  defaultValue={value.finance.working_capital_inr ?? ''}
                  className="control block"
                />
              </label>
              <button className="control" disabled={pending}>
                <Save size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                Save estimate
              </button>
            </form>
          )}
          <Timeline
            root={root}
            milestones={value.plan.milestones}
            evaluatedAt={value.evaluated_at}
          />
          {editable && (
            <form
              className="glass flex flex-wrap items-end gap-3 p-5"
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                save({
                  operation: 'reminder',
                  title: form.get('title'),
                  at: String(form.get('time')) + ':00+05:30',
                });
              }}
            >
              <label>
                Personal reminder
                <input name="title" required maxLength={120} className="control block" />
              </label>
              <label>
                Date and time (IST)
                <input required name="time" type="datetime-local" className="control block" />
              </label>
              <button className="control" disabled={pending}>
                <Plus size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                Add reminder
              </button>
            </form>
          )}
        </>
      )}
      {data && data.archived.length > 0 && !archived && (
        <section className="glass space-y-2 p-5">
          <h2 className="text-xl font-semibold">Archived workspaces</h2>
          {data.archived.map((entry) => (
            <button
              key={entry.id}
              className="control"
              disabled={pending}
              onClick={() =>
                void operate(async () => {
                  const response = await assistantRequest(base, '/' + entry.id);
                  setValue(dashboard.parse(await response.json()));
                  setHistory([]);
                  setPrior(undefined);
                })
              }
            >
              <Archive size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              View archived workspace · {dateTime(entry.updated_at)}
            </button>
          ))}
        </section>
      )}
    </div>
  );
}
