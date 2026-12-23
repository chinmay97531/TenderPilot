'use client';

import { ListFilter, RefreshCw, History, ArrowRight, ArrowLeft } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import {
  analysisInfo,
  analysisOverview,
  categories,
  evidenceHref,
  reasonText,
  stages,
  type Citation,
  type Finding,
  type Result,
} from './analysis';

function EvidenceLinks({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <ul className="space-y-2">
      {citations.map((citation, index) => (
        <li key={citation.version_id + ':' + citation.page + ':' + index}>
          <details className="rounded-xl border border-border px-3 py-2">
            <summary className="cursor-pointer text-sm font-medium text-primary">
              Evidence · version {citation.version_number}, page {citation.page}
              {citation.table ? ', table ' + citation.table : ''}
            </summary>
            <blockquote className="py-2 text-sm text-muted-foreground break-words">
              {citation.quote}
            </blockquote>
            <Link
              className="text-sm font-medium text-primary underline"
              href={evidenceHref(citation)}
            >
              Open source page {citation.page}
            </Link>
          </details>
        </li>
      ))}
    </ul>
  );
}

function Requirement({ finding }: { finding: Finding }) {
  const metadata = [
    ['Value', finding.value],
    ['Normalized INR', finding.amount_inr],
    ['Percentage', finding.percentage ? finding.percentage + '%' : null],
    ['Condition', finding.condition],
    ['Entity', finding.entity],
    ['Unit', finding.unit],
    ['Period', finding.period],
    ['Schedule or item', finding.item],
    ['Supporting document', finding.supporting_document],
    ['Exemption', finding.exemption],
    ['Listing date (IST)', finding.listing_value],
  ].filter(([, value]) => value !== null);
  return (
    <article className="surface space-y-2 p-4">
      <h3 className="text-lg font-semibold capitalize">{finding.key.replaceAll('_', ' ')}</h3>
      <p className="text-sm text-muted-foreground">
        {[
          finding.status,
          finding.classification,
          finding.severity && 'Risk interpretation: ' + finding.severity,
        ]
          .filter(Boolean)
          .join(' · ')
          .replaceAll('_', ' ')}
      </p>
      <p className="break-words">{finding.statement}</p>
      {metadata.length > 0 && (
        <dl className="grid gap-1 text-sm">
          {metadata.map(([label, value]) => (
            <div className="flex flex-wrap gap-2" key={label}>
              <dt className="font-medium">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
      <EvidenceLinks citations={finding.citations} />
    </article>
  );
}

function ResultView({ result }: { result: Result }) {
  const [section, setSection] = useState<keyof typeof categories | 'roadmap'>('overview');
  return (
    <div className="space-y-4">
      <p className="text-sm">
        Source coverage: {result.pages_included} of {result.pages_available} processed pages
        included.
        {result.pages_omitted.length > 0 && ' Some pages or sections were omitted.'}
      </p>
      {result.warnings.map((item) => (
        <p key={item} className="surface p-3 text-sm">
          {item}
        </p>
      ))}
      <nav aria-label="Analysis sections" className="glass flex flex-wrap gap-2 p-3">
        {(
          [...Object.entries(categories), ['roadmap', 'Application roadmap']] as [
            typeof section,
            string,
          ][]
        ).map(([key, label]) => (
          <Button
            key={key}
            variant={section === key ? 'primary' : 'ghost'}
            aria-pressed={section === key}
            onClick={() => setSection(key)}
            leadingIcon={ListFilter}
          >
            {label}
          </Button>
        ))}
      </nav>
      {section === 'roadmap' ? (
        <ol className="grid gap-3">
          {result.roadmap.map((step) => (
            <li className="surface space-y-2 p-4" key={step.title}>
              <h3 className="font-semibold">{step.title}</h3>
              <p className="text-sm text-muted-foreground">
                {step.tender_specific ? 'Tender evidence attached' : 'General guidance'}
              </p>
              <p>{step.guidance}</p>
              {step.prerequisites.map((value) => (
                <p key={value}>{value}</p>
              ))}
              {step.required_documents.map((value) => (
                <p key={value}>{value}</p>
              ))}
              {step.deadline && <p>Deadline: {step.deadline}</p>}
              <EvidenceLinks citations={step.citations} />
            </li>
          ))}
        </ol>
      ) : (
        <div className="grid gap-3">
          {section === 'overview' && result.short_summary && (
            <section className="glass space-y-2 p-4">
              <h2 className="font-semibold">Tender summary</h2>
              <p>{result.short_summary}</p>
              <p className="text-sm text-muted-foreground">{result.complexity}</p>
              <EvidenceLinks citations={result.summary_citations} />
            </section>
          )}
          {result.findings
            .filter((finding) => finding.category === section)
            .map((finding, index) => (
              <Requirement key={finding.key + index} finding={finding} />
            ))}
          {!result.findings.some((item) => item.category === section) && (
            <p className="surface p-4">
              {result.coverage[section] === 'incomplete_source'
                ? 'Source coverage is incomplete for this section.'
                : 'No supported finding was extracted for this section.'}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function AnalysisPanel({ tender }: { tender: string }) {
  const endpoint = '/development/tenders/' + tender + '/analysis/data';
  const [selected, setSelected] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const cache = useQueryClient();
  const key = ['tender-analysis', tender] as const;
  const query = useQuery({
    queryKey: [...key, offset],
    queryFn: async ({ signal }) => {
      const response = await fetch(endpoint + '?offset=' + offset, { signal, cache: 'no-store' });
      if (!response.ok)
        throw new Error(
          response.status === 401 || response.status === 403
            ? 'Access required.'
            : 'Analysis could not be loaded.',
        );
      return analysisOverview.parse(await response.json());
    },
    retry: false,
    refetchInterval: ({ state }) =>
      ['queued', 'processing'].includes(state.data?.status ?? '') ? 2500 : false,
    refetchOnWindowFocus: false,
  });
  const history = useQuery({
    queryKey: [...key, selected],
    enabled: selected !== null,
    queryFn: async ({ signal }) => {
      const response = await fetch(endpoint + '?version=' + selected, {
        signal,
        cache: 'no-store',
      });
      if (!response.ok) throw new Error('This version is unavailable.');
      return analysisInfo.parse(await response.json());
    },
    retry: false,
  });
  const action = useMutation({
    mutationFn: async (retry: boolean) => {
      const response = await fetch(endpoint + (retry ? '?retry=1' : ''), {
        method: 'POST',
        cache: 'no-store',
      });
      if (!response.ok)
        throw new Error(
          'Request could not be queued. Refresh to check the current status and budget.',
        );
      return analysisInfo.parse(await response.json());
    },
    onSuccess: async (job) => {
      cache.setQueryData([...key, 0], (previous: typeof query.data) =>
        previous ? { ...previous, status: job.status, current: job } : previous,
      );
      setOffset(0);
      setSelected(null);
      await cache.invalidateQueries({ queryKey: key });
    },
  });
  const current = selected ? history.data : query.data?.current;
  const status = query.data?.status;
  const pending = status === 'queued' || status === 'processing' || action.isPending;
  return (
    <section className="space-y-4" aria-labelledby="analysis-title">
      <h1 id="analysis-title" className="text-3xl font-semibold">
        AI tender intelligence
      </h1>
      {query.isPending && <LoadingState layout="summary" label="Loading analysis status…" />}
      {query.isError && (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      )}
      {query.data && (
        <div className="glass flex flex-wrap items-center gap-3 p-4">
          {pending && (
            <div aria-hidden className="ascii-flow">
              PDF ── ░▒▓ ── § ── [ ]
            </div>
          )}
          <p role="status" className="font-medium">
            {stages[query.data.status]}
          </p>
          {!query.data.reason && (
            <Button
              variant="primary"
              disabled={pending}
              onClick={() => action.mutate(status === 'failed')}
              leadingIcon={RefreshCw}
            >
              {status === 'failed'
                ? 'Retry analysis'
                : status === 'stale'
                  ? 'Analyze current documents'
                  : pending
                    ? 'Analysis in progress'
                    : status === 'completed' || status === 'partial'
                      ? 'Reuse analysis'
                      : 'Request analysis'}
            </Button>
          )}
          {query.data.reason && <p className="text-sm">{reasonText(query.data.reason)}</p>}
        </div>
      )}
      {action.isError && <ErrorState message={action.error.message} />}
      {current?.error_code && <p className="surface p-3">{reasonText(current.error_code)}</p>}
      {current && (
        <p className="text-sm text-muted-foreground">
          {current.provider === 'mock'
            ? 'Synthetic demonstration · Deterministic mock'
            : 'AI-generated · ' + current.model}
          {current.finished_at && ' · ' + new Date(current.finished_at).toLocaleString()}
          {' · ' + current.source_versions.length + ' source document versions'}
        </p>
      )}
      {selected && history.isPending && (
        <LoadingState layout="summary" label="Loading analysis version…" />
      )}
      {selected && history.isError && <ErrorState message={history.error.message} />}
      {current?.status === 'stale' && (
        <p className="surface p-3">This analysis refers to earlier source material or settings.</p>
      )}
      {current?.result && <ResultView key={current.id} result={current.result} />}
      {query.data && query.data.history.length > 0 && (
        <details className="surface p-4">
          <summary className="cursor-pointer font-medium">Previous analyses</summary>
          <ul className="space-y-2 py-2">
            {query.data.history.map((item) => (
              <li key={item.id}>
                <Button variant="ghost" onClick={() => setSelected(item.id)} leadingIcon={History}>
                  {new Date(item.created_at).toLocaleString()} · {stages[item.status]}
                </Button>
              </li>
            ))}
          </ul>
          {selected && (
            <Button onClick={() => setSelected(null)} leadingIcon={ArrowRight}>
              Show current
            </Button>
          )}
          {offset > 0 && (
            <Button onClick={() => setOffset(offset - 10)} leadingIcon={ArrowLeft}>
              Previous versions
            </Button>
          )}
          {query.data.has_more && (
            <Button onClick={() => setOffset(offset + 10)} leadingIcon={History}>
              More versions
            </Button>
          )}
        </details>
      )}
    </section>
  );
}
