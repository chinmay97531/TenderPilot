'use client';

import {
  Save,
  Trash2,
  ClipboardCheck,
  RefreshCw,
  CircleCheck,
  CircleX,
  CircleHelp,
  ListChecks,
} from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { BidderGlossary, operators, outcomeTitle } from './bidder-guide';
import { AccountError, accountRequest } from './client';
import {
  checklistStates,
  label,
  type Assessment,
  type ChecklistState,
  type Citation,
  type EligibilityView,
} from './types';

type History = { id: string; created_at: string; profile_version: number };

function Evidence({ sources }: { sources: Citation[] }) {
  if (!sources.length) return null;
  return (
    <ul className="space-y-2">
      {sources.map((source, index) => (
        <li key={source.url + '#' + index}>
          <details className="rounded-lg border border-border px-3 py-2">
            <summary className="cursor-pointer text-primary">Evidence · page {source.page}</summary>
            <blockquote className="my-2 text-sm text-muted-foreground">{source.quote}</blockquote>
            <a
              href={source.url + '#page=' + source.page}
              target="_blank"
              rel="noreferrer"
              className="text-primary underline"
            >
              Open official source · {source.title}
            </a>
          </details>
        </li>
      ))}
    </ul>
  );
}

function Checklist({
  row,
  tender,
  update,
}: {
  row: Assessment;
  tender: string;
  update: () => Promise<void>;
}) {
  const [error, setError] = useState('');
  const [pending, setPending] = useState<string>();
  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Personal document checklist</h3>
      {!row.result.checklist.length && (
        <p>No reviewed documents are available for this assessment.</p>
      )}
      {error && <ErrorState message={error} />}
      {row.result.checklist.map((item) => (
        <form
          key={item.id}
          className="surface space-y-3 p-4"
          onSubmit={async (event) => {
            event.preventDefault();
            const values = new FormData(event.currentTarget);
            setPending(item.id);
            setError('');
            try {
              await accountRequest(
                'tenders/' + tender + '/eligibility/' + row.id + '/checklist/' + item.id,
                'PATCH',
                {
                  status: values.get('status') as ChecklistState,
                  notes: String(values.get('notes') ?? '').trim() || null,
                },
              );
              await update();
            } catch (e) {
              setError(e instanceof Error ? e.message : 'Checklist could not be updated.');
            } finally {
              setPending(undefined);
            }
          }}
        >
          <h4 className="font-semibold">{item.title}</h4>
          <p className="text-sm">
            {label(item.classification)} · {label(item.applicability)}
            {item.exemption && ' · ' + item.exemption}
          </p>
          <label className="block">
            Preparation status
            <select
              className="control block w-full max-w-xs"
              name="status"
              defaultValue={item.status}
              disabled={row.stale}
            >
              {checklistStates.map((value) => (
                <option key={value} value={value}>
                  {label(value)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            Private preparation note
            <textarea
              className="control block w-full"
              maxLength={500}
              name="notes"
              defaultValue={item.notes ?? ''}
              disabled={row.stale}
            />
          </label>
          <Button type="submit" disabled={row.stale || pending === item.id} leadingIcon={Save}>
            Save checklist item
          </Button>
          <Evidence sources={item.evidence} />
        </form>
      ))}
    </div>
  );
}

export function EligibilityPanel({ tender, version }: { tender: string; version?: string }) {
  const endpoint = 'tenders/' + tender + '/eligibility';
  const [state, setState] = useState<EligibilityView>();
  const [saved, setSaved] = useState(false);
  const [history, setHistory] = useState<History[]>([]);
  const [section, setSection] = useState('requirements');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [signedOut, setSignedOut] = useState(false);
  const [pending, setPending] = useState(false);
  const load = useCallback(
    async (selected?: string) => {
      const [view, flag, versions] = await Promise.all([
        accountRequest<EligibilityView>(endpoint + (selected ? '?assessment_id=' + selected : '')),
        accountRequest<{ saved: boolean }>('saved-tenders/' + tender),
        accountRequest<History[]>(endpoint + '/history'),
      ]);
      setState(view);
      setSaved(flag.saved);
      setHistory(versions);
    },
    [endpoint, tender],
  );
  useEffect(() => {
    void Promise.resolve()
      .then(() => load(version))
      .catch((e: Error) => {
        if (e instanceof AccountError && e.status === 401) setSignedOut(true);
        else setError(e.message);
      })
      .finally(() => setLoading(false));
  }, [load, version]);

  async function run(path: string, method: string, reload = true) {
    setPending(true);
    setError('');
    try {
      await accountRequest(path, method);
      if (reload) await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not complete the request.');
    } finally {
      setPending(false);
    }
  }
  const row = state?.assessment;
  if (loading)
    return <LoadingState layout="eligibility" label="Loading your eligibility workspace…" />;
  if (signedOut)
    return (
      <div className="glass space-y-3 p-5">
        <h2 className="text-2xl font-semibold">Can I bid for this tender?</h2>
        <p>
          Sign in to compare your declarations with reviewed tender requirements and track your
          application preparation.
        </p>
        <div className="flex gap-3 text-primary">
          <Link href={'/sign-in?next=' + encodeURIComponent('/tenders/' + tender + '/eligibility')}>
            Sign in
          </Link>
          <Link href={'/sign-up?next=' + encodeURIComponent('/tenders/' + tender + '/eligibility')}>
            Create an account
          </Link>
        </div>
      </div>
    );
  return (
    <section className="space-y-5">
      <div className="glass space-y-3 p-5">
        <h2 className="text-2xl font-semibold">Can I bid for this tender?</h2>
        <p className="text-sm text-muted-foreground">
          Advisory only. Confirm your declarations, supporting documents and latest amendments with
          the issuer before bidding.
        </p>
        <Link className="text-primary underline" href={'/tenders/' + tender + '#documents'}>
          Review official documents
        </Link>
        <BidderGlossary />
        {state?.status === 'closed_or_restricted' && (
          <p>
            This listing has no confirmed open bidding opportunity. Closed tenders and reverse
            auctions are excluded from assessment.
          </p>
        )}
        {state?.status === 'evidence_unavailable' && (
          <p>
            Reviewed public requirements are unavailable for this tender. Check the latest clauses
            manually. Missing terms do not imply an exemption.
          </p>
        )}
        {state?.status === 'profile_required' && (
          <p>
            <Link className="text-primary underline" href="/account/onboarding">
              Set up your business profile
            </Link>{' '}
            to request an assessment.
          </p>
        )}
        {error && (
          <ErrorState message={error} onRetry={!state ? () => location.reload() : undefined} />
        )}
        <div className="flex flex-wrap gap-3">
          {state?.status === 'ready' && (
            <Button
              loading={pending}
              leadingIcon={row ? RefreshCw : ClipboardCheck}
              onClick={() => void run(endpoint, 'POST')}
            >
              {row ? 'Recalculate assessment' : 'Request assessment'}
            </Button>
          )}
          {state && (
            <Button
              variant="secondary"
              disabled={pending}
              onClick={() => void run('saved-tenders/' + tender, saved ? 'DELETE' : 'PUT')}
              leadingIcon={Trash2}
            >
              {saved ? 'Remove saved tender' : 'Save tender'}
            </Button>
          )}
        </div>
      </div>
      {row && (
        <>
          <div className="glass tender-summary workspace-panel space-y-2">
            <h3 className="text-xl font-semibold">{outcomeTitle(row.result.overall, row.stale)}</h3>
            {!row.stale &&
              row.result.overall === 'potentially_eligible' &&
              row.result.findings.length > 0 &&
              row.result.findings.every((item) => item.status === 'satisfied') && (
                <p>Reviewed requirements satisfied based on available evidence.</p>
              )}
            <p className="text-sm text-muted-foreground">
              Profile v{row.profile_version} · Reviewed release {row.release_revision} ·{' '}
              {row.result.checklist.length} checklist items
            </p>
            {row.stale && (
              <p role="status">
                Stale assessment. Recalculate after reviewing your current profile and the tender.
              </p>
            )}
            {!row.stale && <p>{row.result.explanation}</p>}
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Object.entries(row.result.counts)
                .filter(([, count]) => count > 0)
                .map(([key, count]) => (
                  <div key={key}>
                    <dt className="text-sm text-muted-foreground">{label(key)}</dt>
                    <dd>{count}</dd>
                  </div>
                ))}
            </dl>
          </div>
          <nav className="glass flex flex-wrap gap-2 p-2" aria-label="Assessment sections">
            {['requirements', 'gaps', 'roadmap', 'checklist'].map((key) => (
              <Button
                key={key}
                leadingIcon={ListChecks}
                variant={key === section ? 'primary' : 'ghost'}
                aria-pressed={key === section}
                onClick={() => setSection(key)}
              >
                {label(key)}
              </Button>
            ))}
          </nav>
          {['requirements', 'gaps'].includes(section) && (
            <div className="space-y-3">
              {section === 'gaps' && (
                <h3 className="text-lg font-semibold">Eligibility and preparation gaps</h3>
              )}
              {section === 'gaps' &&
                !row.result.findings.some(
                  (item) => !['satisfied', 'not_applicable', 'exempted'].includes(item.status),
                ) && <p>No actionable gaps were found in the reviewed requirements.</p>}
              {row.result.findings
                .filter(
                  (item) =>
                    section === 'requirements' ||
                    !['satisfied', 'not_applicable', 'exempted'].includes(item.status),
                )
                .map((item) => (
                  <article
                    className="glass workspace-panel eligibility-finding space-y-2"
                    data-outcome={item.status}
                    key={item.id}
                  >
                    <h3 className="font-semibold">{item.title}</h3>
                    <p className="text-sm">
                      {label(item.category)} · {label(item.classification)}{' '}
                      <span className="status-pill">
                        {item.status === 'satisfied' ? (
                          <CircleCheck size={15} />
                        ) : item.status === 'not_satisfied' ? (
                          <CircleX size={15} />
                        ) : (
                          <CircleHelp size={15} />
                        )}
                        {label(item.status)}
                      </span>
                    </p>
                    <dl className="grid gap-2 text-sm sm:grid-cols-2">
                      <div>
                        <dt className="font-medium">
                          Requirement · {operators[item.operator] ?? label(item.operator)}
                        </dt>
                        <dd>{item.required ?? 'See the cited terms'}</dd>
                      </div>
                      <div>
                        <dt className="font-medium">Your declaration</dt>
                        <dd>{item.declared ?? 'No comparable value'}</dd>
                      </div>
                    </dl>
                    {item.exemption && <p>Exemption clause · {item.exemption}</p>}
                    <p>{item.explanation}</p>
                    <p className="font-medium">{item.next_action}</p>
                    <Evidence sources={item.evidence} />
                  </article>
                ))}
              {section === 'gaps' && (
                <Link className="text-primary underline" href="/account/onboarding">
                  Update your business profile
                </Link>
              )}
            </div>
          )}
          {section === 'roadmap' && (
            <ol className="space-y-3">
              {row.result.roadmap.map((step, index) => (
                <li className="surface space-y-2 p-4" key={index}>
                  <h3 className="font-semibold">{step.title}</h3>
                  <p className="text-sm">
                    {label(step.priority)} · {label(step.completion)}
                    {step.deadline ? ' · Deadline ' + step.deadline : ''}
                  </p>
                  <p>{step.description}</p>
                  <Evidence sources={step.evidence} />
                </li>
              ))}
            </ol>
          )}
          {section === 'checklist' && (
            <Checklist key={row.id} row={row} tender={tender} update={() => load(row.id)} />
          )}
        </>
      )}
      {history.length > 0 && (
        <details className="surface p-4">
          <summary className="cursor-pointer">Past assessments</summary>
          <ul className="mt-3 space-y-2">
            {history.map((item) => (
              <li key={item.id}>
                <Link
                  className="text-primary"
                  href={'/tenders/' + tender + '/eligibility?assessment=' + item.id}
                >
                  Profile version {item.profile_version} ·{' '}
                  {new Date(item.created_at).toLocaleString()}
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
