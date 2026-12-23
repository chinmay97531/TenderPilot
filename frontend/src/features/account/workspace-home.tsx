'use client';

import {
  Trash2,
  Bell,
  Bookmark,
  CalendarClock,
  ClipboardCheck,
  History,
  FileDiff,
  Search,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-react';
import { MarketPanel } from '@/features/tenders/market-panel';
import type { Pulse } from '@/features/tenders/pulse';
import { Suspense, use, createContext, useContext, useState } from 'react';
import { PanelHeading } from '@/components/ui/workspace';
import { closingDate } from '@/features/tenders/catalog';
import { accountRequest } from './client';
import Link from 'next/link';
import type { ProfileView, Tender } from './types';

export const PulseContext = createContext<Promise<Pulse> | null>(null);
export function PulseProvider({
  value,
  children,
}: {
  value: Promise<Pulse> | null;
  children: React.ReactNode;
}) {
  return <PulseContext.Provider value={value}>{children}</PulseContext.Provider>;
}
export function WorkspaceMarket({ pulse, saved }: { pulse: Promise<Pulse>; saved: string }) {
  return <MarketPanel pulse={use(pulse)} saved={saved} />;
}

export type SavedItem = {
  tender: Tender;
  saved_at: string;
  eligibility: 'not_assessed' | 'current' | 'stale';
  preparation: 'none' | 'active' | 'needs_reconciliation';
  relevance: string | null;
};
export type Notice = {
  id: string;
  type: string;
  title: string;
  message: string;
  href: string | null;
  created_at: string;
  read_at: string | null;
};
export type SavedSearch = {
  id: string;
  name: string;
  enabled: boolean;
  notify: boolean;
};
export type PreparationItem = {
  tender_id: string;
  tender_title: string;
  status: 'active' | 'needs_reconciliation';
  href: string | null;
};
const reviewLabels: Record<string, string> = {
  experience_exemption: 'Experience exemption documented',
  turnover_exemption: 'Turnover exemption documented',
  emd_exemption: 'EMD exemption documented',
  zero_years: 'Explicit zero-year experience floor',
  review: 'For further review',
  missing: 'Missing information or unmet terms',
};

export type RecommendationItem = {
  review_signals?: string[];
  documents?: string[];
  tender: Tender;
  kind: string;
  reasons: string[];
  relevance: string;
};
export type DashboardData = {
  profile: ProfileView;
  saved: SavedItem[];
  upcoming: Tender[];
  recently_viewed?: Tender[];
  recommendations: RecommendationItem[];
  assessments: {
    assessment_id: string;
    tender_id: string;
    tender_title: string;
    overall: string;
    stale: boolean;
    gaps: number;
    ready_documents?: number;
    required_documents?: number;
  }[];
  preparations: PreparationItem[];
  searches: SavedSearch[];
  notices: Notice[];
  unread: number;
};

const eligibilityCopy = {
  not_assessed: 'Eligibility has not been assessed.',
  current: 'Eligibility assessment is current.',
  stale: 'Eligibility assessment is out of date.',
};
const preparationCopy = {
  none: 'No preparation workspace.',
  active: 'Preparation workspace is active.',
  needs_reconciliation: 'Preparation workspace needs reconciliation.',
};

function TenderLink({ tender, base }: { tender: Tender; base: string }) {
  return (
    <Link className="font-semibold text-primary hover:underline" href={base + tender.id}>
      {tender.title}
    </Link>
  );
}

export function WorkspaceHome({ data, demo = false }: { data: DashboardData; demo?: boolean }) {
  const pulse = useContext(PulseContext);
  const tenderBase = demo ? '/development/tenders/' : '/tenders/';
  const [removed, setRemoved] = useState<string[]>([]);
  const [saving, setSaving] = useState<string>();
  const [saveError, setSaveError] = useState('');
  const [ordering, setOrdering] = useState('saved');
  const [reviewFilter, setReviewFilter] = useState('');
  const [recommendOrder, setRecommendOrder] = useState('relevance');
  const saved = data.saved.filter((item) => !removed.includes(item.tender.id));
  const byDeadline = (left: Tender, right: Tender) =>
    (left.closes_at ? Date.parse(left.closes_at) : Infinity) -
    (right.closes_at ? Date.parse(right.closes_at) : Infinity);
  const amendments = data.notices.filter((item) => item.type === 'corrigendum');
  const upcoming = data.upcoming.filter((item) => !removed.includes(item.id));
  if (ordering === 'deadline') saved.sort((a, b) => byDeadline(a.tender, b.tender));
  const ordered =
    recommendOrder === 'deadline'
      ? [...data.recommendations].sort((a, b) => byDeadline(a.tender, b.tender))
      : data.recommendations;
  const recommendations = ordered.filter(
    (item) => !reviewFilter || item.review_signals?.includes(reviewFilter),
  );
  const signals = new Set(ordered.flatMap((item) => item.review_signals ?? []));

  async function unsave(id: string) {
    setSaving(id);
    setSaveError('');
    try {
      await accountRequest('saved-tenders/' + id, 'DELETE');
      setRemoved((prior) => [...prior, id]);
    } catch {
      setSaveError('The saved tender could not be removed.');
    } finally {
      setSaving(undefined);
    }
  }
  return (
    <>
      {pulse && (
        <Suspense
          fallback={
            <div role="status" className="skeleton min-h-44">
              <span className="sr-only">Loading market overview</span>
            </div>
          }
        >
          <WorkspaceMarket
            pulse={pulse}
            saved={saved.length + (data.saved.length === 20 ? '+' : '')}
          />
        </Suspense>
      )}
      <nav className="grid grid-cols-2 gap-2 xl:grid-cols-4" aria-label="Bid overview">
        {(
          [
            ['Recommended', ordered.length, '#recommended', Sparkles],
            ['Upcoming deadlines', upcoming.length, '#deadlines', CalendarClock],
            ['Recent amendments', amendments.length, '#amendments', FileDiff],
            [
              'Needs reconciliation',
              data.preparations.filter((row) => row.status === 'needs_reconciliation').length,
              '#bid-preparation',
              ClipboardCheck,
            ],
          ] as const
        ).map(([label, value, href, Icon]) => (
          <a
            key={href}
            aria-label={label + ' ' + value}
            href={href}
            className="glass interactive flex flex-wrap items-center justify-between gap-2 p-3 text-sm"
          >
            <Icon size={17} className="text-primary" aria-hidden />
            <span className="flex-1">{label}</span>
            <span className="font-mono text-lg font-semibold">{value}</span>
          </a>
        ))}
      </nav>
      <div className="dashboard-grid">
        <div className="dashboard-lane">
          <section id="recommended" className="glass workspace-panel dashboard-recommended">
            <PanelHeading title="Recommended tenders" icon={Sparkles} />
            <p className="text-sm text-muted-foreground">
              Relevance reflects your profile and preferences. Review eligibility separately.
            </p>
            {(signals.size > 0 || reviewFilter) && (
              <>
                <label className="block text-sm">
                  Filter this shortlist
                  <select
                    className="control block w-full max-w-full"
                    value={reviewFilter}
                    onChange={(event) => setReviewFilter(event.target.value)}
                  >
                    <option value="">All matches</option>
                    {Object.entries(reviewLabels)
                      .filter(([key]) => signals.has(key) || reviewFilter === key)
                      .map(([key, name]) => (
                        <option value={key} key={key}>
                          {name}
                        </option>
                      ))}
                  </select>
                </label>
                <p className="text-sm text-muted-foreground">
                  Confirm conditions and proof before claiming an exemption. Missing terms remain
                  unknown.
                </p>
                {reviewFilter && (
                  <p role="status">
                    {recommendations.length} of {ordered.length} matches
                  </p>
                )}
              </>
            )}
            {!ordered.length && (
              <p className="text-sm text-muted-foreground">
                Add categories, locations, or capabilities to see matching public tenders.
              </p>
            )}
            {recommendations.length > 1 && (
              <label className="dashboard-order">
                Sort recommendations
                <select
                  className="control"
                  value={recommendOrder}
                  onChange={(event) => setRecommendOrder(event.target.value)}
                >
                  <option value="relevance">Relevance</option>
                  <option value="deadline">Closing soon</option>
                </select>
              </label>
            )}
            <ul className="mt-3 grid gap-3">
              {recommendations.map((item) => (
                <li
                  key={item.tender.id}
                  className="space-y-2 rounded-xl border border-border bg-card/60 p-4 wrap-anywhere"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-mono text-muted-foreground">
                      {item.tender.reference_number}
                    </span>
                    {Number.isFinite(Number(item.relevance)) && (
                      <span className="rounded-md bg-primary/10 px-2 py-1 font-semibold text-primary">
                        {Math.round(Number(item.relevance) * 100)}% relevance
                      </span>
                    )}
                  </div>
                  <TenderLink tender={item.tender} base={tenderBase} />
                  {item.tender.closes_at && (
                    <p className="text-sm text-muted-foreground">
                      Closes {closingDate(item.tender.closes_at)}
                    </p>
                  )}
                  <ul>
                    {item.reasons.map((reason) => (
                      <li className="text-sm" key={reason}>
                        {reason}
                      </li>
                    ))}
                  </ul>
                  {item.review_signals
                    ?.filter((key) => key.endsWith('_exemption') || key === 'zero_years')
                    .map((key) => (
                      <p className="text-sm font-medium" key={key}>
                        {reviewLabels[key]}
                      </p>
                    ))}
                  {!!item.documents?.length && (
                    <details className="text-sm">
                      <summary className="cursor-pointer">Documents to check</summary>
                      <ul>
                        {item.documents.map((doc) => (
                          <li key={doc}>{doc}</li>
                        ))}
                      </ul>
                      Open the assessment for full requirements and applicability.
                    </details>
                  )}
                  <Link
                    className="text-sm text-primary underline"
                    href={tenderBase + item.tender.id + '/eligibility'}
                  >
                    Review eligibility
                  </Link>
                </li>
              ))}
            </ul>
          </section>
          <section id="saved-tenders" className="glass workspace-panel dashboard-saved-tenders">
            <PanelHeading title="Saved tenders" icon={Bookmark} />
            {!saved.length && (
              <p className="text-sm text-muted-foreground">No public tenders saved.</p>
            )}
            {saved.length > 1 && (
              <label className="dashboard-order">
                Sort saved tenders
                <select
                  className="control"
                  value={ordering}
                  onChange={(event) => setOrdering(event.target.value)}
                >
                  <option value="saved">Recently saved</option>
                  <option value="deadline">Closing soon</option>
                </select>
              </label>
            )}
            {saveError && (
              <p role="alert" className="text-destructive">
                {saveError}
              </p>
            )}
            <ul className="workspace-rows">
              {saved.map((item) => (
                <li key={item.tender.id}>
                  <TenderLink tender={item.tender} base={tenderBase} />
                  <p className="status-pill my-1 capitalize">
                    {item.tender.status ?? 'Status unavailable'}
                  </p>
                  <p className="text-sm">{eligibilityCopy[item.eligibility]}</p>
                  <p className="text-sm">{preparationCopy[item.preparation]}</p>
                  {!demo && (
                    <button
                      type="button"
                      className="dashboard-link"
                      disabled={!!saving}
                      onClick={() => void unsave(item.tender.id)}
                    >
                      <Trash2 size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      {saving === item.tender.id ? 'Removing…' : 'Remove saved tender'}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
          <section id="bid-preparation" className="glass workspace-panel dashboard-bid-preparation">
            <PanelHeading title="Preparation" icon={ClipboardCheck} />
            {!data.preparations.length && (
              <p className="text-sm text-muted-foreground">No active preparation workspaces.</p>
            )}
            <ul className="workspace-rows">
              {data.preparations.map((item) => (
                <li key={item.tender_id}>
                  {item.href ? (
                    <Link
                      className="text-primary underline"
                      href={(demo ? tenderBase : '/tenders/') + item.tender_id + '/preparation'}
                    >
                      {item.tender_title}
                    </Link>
                  ) : (
                    item.tender_title
                  )}
                  <p className="text-sm">
                    {item.status === 'needs_reconciliation'
                      ? 'Needs reconciliation'
                      : 'Active workspace'}
                  </p>
                </li>
              ))}
            </ul>
          </section>
          <section
            id="eligibility-assessments"
            className="glass workspace-panel dashboard-eligibility-assessments"
          >
            <PanelHeading title="Eligibility assessments" icon={ShieldCheck} />
            {!data.assessments.length && (
              <p className="text-sm text-muted-foreground">No eligibility assessments yet.</p>
            )}
            <ul>
              {data.assessments.map((item) => (
                <li key={item.assessment_id}>
                  <Link
                    className="text-primary underline"
                    href={
                      tenderBase +
                      item.tender_id +
                      '/eligibility' +
                      (demo ? '' : '?assessment=' + item.assessment_id)
                    }
                  >
                    {item.tender_title}
                  </Link>
                  <p className="text-sm text-muted-foreground">
                    {item.stale ? 'Needs review' : item.overall.replaceAll('_', ' ')} · {item.gaps}{' '}
                    {item.gaps === 1 ? 'gap' : 'gaps'}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        </div>
        <div className="dashboard-lane">
          <section id="deadlines" className="glass workspace-panel dashboard-deadlines">
            <PanelHeading title="Upcoming deadlines" icon={CalendarClock} />
            {!upcoming.length && (
              <p className="text-sm text-muted-foreground">
                No upcoming deadlines from your saved tenders.
              </p>
            )}
            <ul className="workspace-rows">
              {upcoming.map((tender) => (
                <li key={tender.id}>
                  <TenderLink tender={tender} base={tenderBase} />
                  {tender.closes_at && (
                    <p className="text-sm text-muted-foreground">{closingDate(tender.closes_at)}</p>
                  )}
                </li>
              ))}
            </ul>
          </section>
          <section id="amendments" className="glass workspace-panel">
            <PanelHeading title="Recent amendments" icon={FileDiff} />
            {!amendments.length && (
              <p className="text-sm text-muted-foreground">
                No corrigenda in recent alerts. Confirm with the issuer.
              </p>
            )}
            <ul className="workspace-rows">
              {amendments.map(({ id, href, message, created_at }) => (
                <li key={id} className="text-sm wrap-anywhere">
                  <p>{message}</p>
                  <p className="text-muted-foreground">{closingDate(created_at)}</p>
                  {href && /^\/tenders\/[a-f0-9-]{36}$/i.test(href) && (
                    <Link
                      className="inline-flex items-center min-h-10 text-primary underline"
                      href={(demo ? '/development' : '') + href + '#corrigenda'}
                    >
                      Review amendment
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          </section>
          <section id="profile" className="glass workspace-panel dashboard-profile">
            <PanelHeading title="Business profile" icon={UserRound} />
            <p>
              {data.profile.complete_sections.length} of {data.profile.available_sections} sections
              contain information.
            </p>
            <progress
              className="onboarding-progress my-3"
              aria-label="Business profile completion"
              value={data.profile.complete_sections.length}
              max={data.profile.available_sections || 1}
            />
            {demo && <p>Use fictional business details only.</p>}
            <Link className="text-primary underline" href="/account/onboarding">
              {data.profile.data.completed ? 'Edit profile' : 'Continue onboarding'}
            </Link>
          </section>
          <section id="notifications" className="glass workspace-panel dashboard-notifications">
            <PanelHeading title="Notifications" icon={Bell} />
            <p className="status-pill mb-2">{data.unread} unread</p>
            {amendments.length > 0 && (
              <a className="block text-sm text-primary underline" href="#amendments">
                See amendment alerts
              </a>
            )}
            {!data.notices.length && (
              <p className="text-sm text-muted-foreground">
                No alerts yet. Save a search or a tender.
              </p>
            )}
            <ul className="workspace-rows">
              {data.notices
                .filter((item) => item.type !== 'corrigendum')
                .map((notice) => (
                  <li key={notice.id}>
                    <p className="font-medium">{notice.title}</p>
                    <p className="text-sm">{notice.message}</p>
                  </li>
                ))}
            </ul>
            <Link className="text-primary underline" href="/account/notifications">
              Open notification center
            </Link>
          </section>
          <section id="saved-searches" className="glass workspace-panel dashboard-saved-searches">
            <PanelHeading title="Saved searches" icon={Search} />
            {!data.searches.length && (
              <p className="text-sm text-muted-foreground">
                Save a keyword or location to watch new public tenders.
              </p>
            )}
            <ul className="workspace-rows">
              {data.searches.map((search) => (
                <li key={search.id}>
                  {search.name}
                  {!search.enabled && ' · Disabled'}
                </li>
              ))}
            </ul>
            <Link className="text-primary underline" href="/account/searches">
              Manage saved searches
            </Link>
          </section>
          {!demo && (
            <section
              id="recently-viewed"
              className="glass workspace-panel dashboard-recently-viewed"
            >
              <PanelHeading title="Recently viewed tenders" icon={History} />
              {data.recently_viewed?.length ? (
                <ul>
                  {data.recently_viewed.map((tender) => (
                    <li key={tender.id}>
                      <TenderLink tender={tender} base={tenderBase} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No recently viewed tenders.</p>
              )}
            </section>
          )}
        </div>
      </div>
    </>
  );
}
