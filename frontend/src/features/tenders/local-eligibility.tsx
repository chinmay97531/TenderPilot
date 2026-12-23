'use client';

import { ShieldCheck, History } from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { z } from 'zod';
import { BidderGlossary, operators, outcomeTitle } from '@/features/account/bidder-guide';
import { AssistantError, assistantRequest, jsonRequest } from '@/features/assistant/client';

const coverage = z.object({
  identified: z.number(),
  verified: z.number(),
  pending: z.number(),
  rejected: z.number(),
  complete: z.boolean(),
  conflicts: z.number(),
});
const citation = z.object({
  title: z.string(),
  url: z.string(),
  quote: z.string(),
  page: z.number(),
});
const finding = z.object({
  id: z.string(),
  title: z.string(),
  status: z.string(),
  operator: z.string().optional(),
  required: z.string().nullable(),
  declared: z.string().nullable(),
  next_action: z.string(),
  action_category: z.string().nullish(),
  classification: z.string(),
  explanation: z.string(),
  exemption: z.string().nullable(),
  evidence: z.array(citation),
});
const assessment = z.object({
  id: z.uuid(),
  created_at: z.string(),
  stale: z.boolean(),
  snapshot: z.object({
    coverage,
    first_time_bidder: z.boolean(),
    result: z.object({ overall: z.string(), explanation: z.string(), findings: z.array(finding) }),
  }),
});
const summary = z.object({
  open: z.boolean(),
  profile: z
    .object({
      name: z.string().nullable(),
      structure: z.string(),
      version: z.number(),
      completed_sections: z.number(),
      available_sections: z.number(),
    })
    .nullable(),
  review: z
    .object({
      stale: z.boolean(),
      stage: z.string(),
      coverage,
      contents: z.object({
        items: z.array(
          z.object({
            id: z.string(),
            title: z.string(),
            state: z.string(),
            sources: z.array(
              z
                .object({
                  document_name: z.string(),
                  page_start: z.number(),
                  passage: z.string(),
                  url: z.string(),
                })
                .transform((source) => ({
                  title: source.document_name,
                  page: source.page_start,
                  quote: source.passage,
                  url: source.url,
                })),
            ),
          }),
        ),
      }),
    })
    .nullable(),
  assessment: assessment.nullable(),
});
type Assessment = z.output<typeof assessment>;
const readable = (value: string) => value.replaceAll('_', ' ');
function Evidence({
  tender,
  sources,
  catalog,
}: {
  tender: string;
  sources: z.output<typeof citation>[];
  catalog: boolean;
}) {
  return (
    <ul className="space-y-1">
      {sources.map(
        (source, index) =>
          source.url.startsWith('/development/tenders/' + tender + '/documents/') && (
            <li key={source.url + index}>
              <Link
                className="text-primary underline"
                href={catalog ? source.url.slice('/development'.length) : source.url}
              >
                {source.title} · Page {source.page}
              </Link>
              <details>
                <summary className="cursor-pointer">Supporting clause</summary>
                <blockquote>{source.quote}</blockquote>
              </details>
            </li>
          ),
      )}
    </ul>
  );
}

export function LocalEligibility({
  tender,
  catalog = false,
}: {
  tender: string;
  catalog?: boolean;
}) {
  const root = (catalog ? '/tenders/' : '/development/tenders/') + tender;
  const base = catalog ? '/api/workspace' + root + '/preparation/' : root + '/assistant/data/';
  const eligibility = catalog ? root + '/preparation/eligibility' : root + '/eligibility';
  const [data, setData] = useState<z.output<typeof summary> | null>(null);
  const [result, setResult] = useState<Assessment | null>(null);
  const [history, setHistory] = useState<Assessment[]>([]);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState('');
  const [signIn, setSignIn] = useState(false);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    const cancel = new AbortController();
    void assistantRequest(base, 'eligibility', { signal: cancel.signal })
      .then((response) => response.json())
      .then((json: unknown) => {
        const current = summary.parse(json);
        if (cancel.signal.aborted) return;
        setData(current);
        setResult(current.assessment);
      })
      .catch((cause: unknown) => {
        if (cancel.signal.aborted) return;
        if (cause instanceof AssistantError && cause.status === 401) setSignIn(true);
        else setError('Eligibility could not be loaded.');
      });
    return () => cancel.abort();
  }, [base]);

  async function calculate() {
    setPending(true);
    setError('');
    try {
      const response = await assistantRequest(base, 'eligibility', jsonRequest('POST'));
      setResult(assessment.parse(await response.json()));
      setHistory([]);
    } catch (cause) {
      if (cause instanceof AssistantError && cause.status === 401) setSignIn(true);
      else setError(cause instanceof AssistantError ? cause.message : 'Assessment failed.');
    } finally {
      setPending(false);
    }
  }

  async function loadHistory() {
    try {
      const response = await assistantRequest(base, 'eligibility/history');
      setHistory(z.array(assessment).parse(await response.json()));
    } catch {
      setError('Assessment history could not be loaded.');
    }
  }

  if (signIn)
    return (
      <Link
        className="text-primary underline"
        href={'/account/login?next=' + encodeURIComponent(eligibility)}
      >
        Sign in to view personal eligibility
      </Link>
    );
  if (!data)
    return error ? (
      <p role="alert">{error}</p>
    ) : (
      <LoadingState layout="eligibility" label="Loading eligibility…" />
    );
  const review = data.review;
  const findings = result?.snapshot.result.findings ?? [];
  const status = result?.snapshot.result.overall ?? '';
  const canAssess =
    data.open &&
    !!data.profile &&
    review?.stage === 'reviewed' &&
    !review.stale &&
    review.coverage.verified > 0;
  return (
    <div className="space-y-5">
      <section className="glass space-y-3 p-5">
        <h2 className="text-xl font-semibold">Can I bid for this tender?</h2>
        <p className="text-sm text-muted-foreground">
          Advisory only. Verify declarations and the latest clauses before bidding.
        </p>
        <BidderGlossary />
        {data.profile && (
          <p>
            {data.profile.name || readable(data.profile.structure)} ·{' '}
            {data.profile.completed_sections} of {data.profile.available_sections} profile sections
          </p>
        )}
        <Link className="text-primary underline" href="/account/onboarding">
          {data.profile ? 'Edit business profile' : 'Set up your business profile'}
        </Link>
        <p role="status">
          {!review
            ? 'No source requirements have been reviewed.'
            : review.stale
              ? 'Tender documents or corrigenda changed. A fresh review is required.'
              : review.stage === 'extracted'
                ? 'Cited candidates are awaiting operator review.'
                : 'Reviewed source available.'}
        </p>
        {review && (
          <p>
            {review.coverage.verified} of {review.coverage.identified} requirements verified ·{' '}
            {review.coverage.pending} pending · {review.coverage.conflicts} conflicting
          </p>
        )}
        {review && !review.coverage.complete && <p>Requirement coverage is incomplete.</p>}
        {!data.open && <p>The tender has no confirmed open submission opportunity.</p>}
        <div className="flex flex-wrap gap-3">
          {canAssess && (
            <button className="control" disabled={pending} onClick={() => void calculate()}>
              <ShieldCheck size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              {pending ? 'Evaluating…' : result ? 'Recalculate assessment' : 'Run assessment'}
            </button>
          )}
          {result && (
            <button className="control" onClick={() => void loadHistory()}>
              <History size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              Load assessment history
            </button>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
      </section>
      {review &&
        review.contents.items.some((item) => !['verified', 'rejected'].includes(item.state)) && (
          <details className="glass space-y-3 p-4">
            <summary>Requirements awaiting review</summary>
            {review.contents.items
              .filter((item) => !['verified', 'rejected'].includes(item.state))
              .map((item) => (
                <div className="space-y-1" key={item.id}>
                  <p>
                    {item.title} · {readable(item.state)}
                  </p>
                  <Evidence tender={tender} catalog={catalog} sources={item.sources} />
                </div>
              ))}
          </details>
        )}
      {history.length > 0 && (
        <section className="glass space-y-2 p-4">
          <h2 className="font-semibold">Assessment history</h2>
          {history.map((item) => (
            <button className="control mr-2" key={item.id} onClick={() => setResult(item)}>
              <History size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              {new Date(item.created_at).toLocaleString()}
              {item.stale ? ' · Outdated' : ''}
            </button>
          ))}
        </section>
      )}
      {result && (
        <section className="glass space-y-4 p-5">
          <h2 className="text-xl font-semibold">{outcomeTitle(status, result.stale)}</h2>
          {!result.stale && <p>{result.snapshot.result.explanation}</p>}
          {result.stale && (
            <p role="status">
              This assessment is outdated. Recalculate after the profile and requirements are
              current.
            </p>
          )}
          <p>Assessed {new Date(result.created_at).toLocaleString()}</p>
          <p>
            {findings.filter((item) => item.status === 'satisfied').length} satisfied ·{' '}
            {
              findings.filter(
                (item) => item.status === 'not_satisfied' && item.classification === 'mandatory',
              ).length
            }{' '}
            mandatory unmet · {findings.filter((item) => item.status === 'exempted').length}{' '}
            exemptions ·{' '}
            {
              findings.filter((item) =>
                [
                  'information_required',
                  'conditional',
                  'manual_review_required',
                  'source_conflict',
                  'source_incomplete',
                ].includes(item.status),
              ).length
            }{' '}
            need more information or review
          </p>
          {result.snapshot.first_time_bidder && (
            <p>
              Starting out? Review each declaration and gather evidence for the clauses below before
              applying.
            </p>
          )}
          <Link
            className="text-primary underline"
            href={catalog ? '/assistant?tender=' + tender : root + '/assistant?explain=1'}
          >
            Ask the assistant to explain my assessment
          </Link>
          <label className="block">
            Filter requirements by status
            <select
              className="control ml-2"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            >
              <option value="">All statuses</option>
              {[...new Set(findings.map((item) => item.status))].map((item) => (
                <option key={item} value={item}>
                  {readable(item)}
                </option>
              ))}
            </select>
          </label>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  {[
                    'Tender requirement',
                    'Required value',
                    'Declared value',
                    'Status',
                    'Source',
                    'Next action',
                  ].map((heading) => (
                    <th scope="col" className="p-2" key={heading}>
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {findings
                  .filter((item) => !filter || item.status === filter)
                  .map((item) => (
                    <tr className="border-t border-border" key={item.id}>
                      <th scope="row" className="p-2">
                        {item.title}
                        <br />
                        {item.classification}
                      </th>
                      <td className="p-2">
                        {item.operator && (
                          <p className="font-medium">
                            {operators[item.operator] ?? readable(item.operator)}
                          </p>
                        )}
                        {item.required ?? 'Manual review'}
                      </td>
                      <td className="p-2">{item.declared ?? 'Unknown'}</td>
                      <td className="p-2">
                        {readable(item.status)}
                        {item.exemption && <p>{item.exemption}</p>}
                      </td>
                      <td className="p-2">
                        <Evidence tender={tender} catalog={catalog} sources={item.evidence} />
                      </td>
                      <td className="p-2">
                        {item.action_category && (
                          <p className="font-medium">{readable(item.action_category)}</p>
                        )}
                        <p>{item.next_action}</p>
                        <p>{item.explanation}</p>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
