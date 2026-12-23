'use client';
import Link from 'next/link';
import { Artwork, Facts, useClock } from './brief';
import { useContext, Suspense, type ReactNode } from 'react';
import { useSearchParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowUpRight,
  ArrowRight,
  Bookmark,
  CalendarClock,
  ClipboardCheck,
  ShieldCheck,
  Sparkles,
  Activity,
  FileSearch,
  Search,
  Building2,
  type LucideIcon,
} from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
import { ErrorState } from '@/components/ui/error-state';
import { buttonClass } from '@/components/ui/button';
import dynamic from 'next/dynamic';
import { accountRequest } from './client';
import { PulseContext, WorkspaceMarket, type DashboardData } from './workspace-home';
import type { UserAccount } from './types';
import { urgency } from './deadlines';
import { Opportunities } from './opportunities';

const PreparationWorkspace = dynamic(
  () => import('@/features/preparation/workspace').then((m) => m.PreparationWorkspace),
  { loading: () => <LoadingState layout="bid-preparation" label="Opening bid preparation" /> },
);

const EligibilityPanel = dynamic(
  () => import('./eligibility-panel').then((m) => m.EligibilityPanel),
  { loading: () => <LoadingState layout="eligibility" label="Opening assessment" /> },
);
function Preview({
  title,
  route,
  icon: Icon,
  children,
}: {
  title: string;
  route: string;
  icon: LucideIcon;
  children: ReactNode;
}) {
  return (
    <section className="pane" id={route}>
      <div className="pane-head">
        <Icon />
        <h2>{title}</h2>
        <Link aria-label={'View all ' + title} href={'/account/' + route}>
          View all <ArrowRight size={14} />
        </Link>
      </div>
      {children}
    </section>
  );
}
function Overview({ data, user }: { data: DashboardData; user: UserAccount }) {
  const pulse = useContext(PulseContext);
  const now = useClock(data.upcoming);
  const hour = new Date(now).getHours();
  const due = data.upcoming.filter((t) => urgency(t, now) >= 0);
  const current = data.assessments.filter((a) => !a.stale).length;
  const ready = data.assessments
    .filter((a) => !a.stale)
    .reduce((n, a) => n + (a.ready_documents ?? 0), 0);
  const required = data.assessments
    .filter((a) => !a.stale)
    .reduce((n, a) => n + (a.required_documents ?? 0), 0);
  return (
    <div className="grid gap-5">
      <header className="desk-title">
        <div>
          <h1>
            Good {hour < 12 ? 'morning' : hour < 17 ? 'afternoon' : 'evening'},{' '}
            {user.full_name.split(' ')[0]}
          </h1>
          <p>{data.profile.data.business.name || 'Your workspace'} · Procurement overview</p>
        </div>
      </header>
      {!data.profile.data.completed && (
        <Link className="pane" href="/account/onboarding">
          <Building2 className="inline mr-2" />
          Complete your business profile to personalize recommendations{' '}
          <ArrowRight className="inline" />
        </Link>
      )}
      <div className="metric-row">
        {(
          [
            [
              Bookmark,
              'Saved tenders',
              data.saved.length + (data.saved.length === 20 ? '+' : ''),
              'saved-tenders',
            ],
            [CalendarClock, 'Upcoming in preview', due.length, 'deadlines'],
            [ShieldCheck, 'Recent assessments', data.assessments.length, 'eligibility'],
            [ClipboardCheck, 'Recent bid plans', data.preparations.length, 'bid-preparation'],
          ] as const
        ).map(([Icon, title, value, path]) => (
          <Link className="pane desk-stat" href={'/account/' + path} key={title}>
            <Icon />
            <div>
              <strong>{value}</strong>
              {title}
            </div>
          </Link>
        ))}
      </div>
      <div className="overview-grid">
        <Preview title="Recommended for you" icon={Sparkles} route="recommendations">
          {data.recommendations.slice(0, 3).map(({ tender: t }) => (
            <Link className="brief" key={t.id} href={'/tenders/' + t.id}>
              <Artwork t={t} />
              <div>
                <strong>{t.title}</strong>
                <small>{t.organization}</small>
                <Facts t={t} />
              </div>
              <ArrowRight size={17} />
            </Link>
          ))}
          {!data.recommendations.length && (
            <Link href="/account/onboarding">No matches yet. Review your preferences →</Link>
          )}
        </Preview>
        <Preview title="Upcoming deadlines" icon={CalendarClock} route="deadlines">
          {due.slice(0, 3).map((t) => (
            <Link className="deadline-row" key={t.id} href={'/tenders/' + t.id}>
              <i data-urgency={urgency(t, now)} />
              <span className="truncate">{t.title}</span>
              <time>
                {new Date(t.closes_at!).toLocaleDateString('en-IN', {
                  day: 'numeric',
                  month: 'short',
                  timeZone: 'Asia/Kolkata',
                })}
              </time>
            </Link>
          ))}
          {!due.length && <p>No closing dates in this preview.</p>}
        </Preview>
        <Preview title="Eligibility overview" icon={ShieldCheck} route="eligibility">
          <div className="flex items-center gap-4">
            <div
              className="desk-ring"
              style={{
                background: current
                  ? 'conic-gradient(var(--success) ' +
                    (100 * current) / data.assessments.length +
                    '%,var(--warning) 0)'
                  : 'var(--border)',
              }}
            >
              <strong>{data.assessments.length}</strong>
            </div>
            <div>
              <p>{current} current</p>
              <p>{data.assessments.length - current} need an update</p>
            </div>
          </div>
        </Preview>
        <Preview title="Saved tenders" icon={Bookmark} route="saved-tenders">
          <div className="flex gap-2">
            {data.saved.slice(0, 3).map(({ tender: t }) => (
              <Link key={t.id} href={'/tenders/' + t.id} aria-label={t.title} title={t.title}>
                <Artwork t={t} />
              </Link>
            ))}
            {!data.saved.length && <Link href="/tenders">Explore tenders →</Link>}
          </div>
        </Preview>
        <Preview title="Bid preparation" icon={ClipboardCheck} route="bid-preparation">
          {required ? (
            <>
              <p>
                {ready} / {required} documents marked available
              </p>
              <progress
                aria-label="Documents marked available in current assessments"
                value={ready}
                max={required}
              />
              <small>Recent assessments · self-reported</small>
            </>
          ) : (
            <p>No required documents in current assessments.</p>
          )}
        </Preview>
        <Preview title="Recent activity" icon={Activity} route="notifications">
          {data.notices.slice(0, 3).map((n) => (
            <Link className="deadline-row" key={n.id} href={n.href || '/account/notifications'}>
              <Activity size={14} />
              <span className="truncate">{n.title}</span>
              <ArrowRight size={14} />
            </Link>
          ))}
          {!data.notices.length && <p>No alerts yet.</p>}
        </Preview>
        <section className="pane desk-promo">
          <div>
            <h2>Analyze a tender document</h2>
            <p>Check requirements, follow citations and build your checklist.</p>
            <Link className={buttonClass('primary')} href="/assistant">
              <Sparkles size={17} />
              Ask TenderPilot <ArrowRight size={16} />
            </Link>
          </div>
          <FileSearch aria-hidden />
        </section>
      </div>
      {data.recently_viewed?.length ? (
        <details className="pane">
          <summary>Recently viewed</summary>
          {data.recently_viewed.map((t) => (
            <Link className="block py-2" key={t.id} href={'/tenders/' + t.id}>
              {t.title}
            </Link>
          ))}
        </details>
      ) : null}
      {pulse && (
        <Suspense fallback={<LoadingState label="Loading source health" layout="summary" />}>
          <WorkspaceMarket
            pulse={pulse}
            saved={data.saved.length + (data.saved.length === 20 ? '+' : '')}
          />
        </Suspense>
      )}
    </div>
  );
}
function BidDesk({ data, prepare }: { data: DashboardData; prepare: boolean }) {
  const params = useSearchParams();
  const choices = new Map<string, string>();
  for (const row of [
    ...(prepare ? data.preparations : data.assessments),
    ...data.assessments,
    ...data.preparations,
  ])
    choices.set(row.tender_id, row.tender_title);
  for (const t of [
    ...data.saved.map((s) => s.tender),
    ...(data.recently_viewed ?? []),
    ...data.recommendations.map((r) => r.tender),
  ])
    choices.set(t.id, t.title);
  const id = choices.has(params.get('tender') ?? '')
    ? params.get('tender')
    : choices.keys().next().value;
  const profile = data.profile;
  return (
    <div className="grid gap-5">
      <header className="desk-title">
        <div>
          <h1>Eligibility &amp; bid preparation</h1>
          <p>Review the issuer’s terms before deciding whether to bid.</p>
        </div>
      </header>
      <nav className="desk-tools">
        <Link
          className={buttonClass(!prepare ? 'primary' : 'secondary')}
          href={'/account/eligibility' + (id ? '?tender=' + id : '')}
        >
          <ShieldCheck size={17} />
          Eligibility check
        </Link>
        <Link
          className={buttonClass(prepare ? 'primary' : 'secondary')}
          href={'/account/bid-preparation' + (id ? '?tender=' + id : '')}
        >
          <ClipboardCheck size={17} />
          Bid preparation
        </Link>
      </nav>
      <div className="split-pane">
        <aside className="grid gap-4">
          <div className="pane grid gap-3">
            <h2>Selected tender</h2>
            {id && (
              <>
                <select
                  className="control w-full"
                  aria-label="Select tender"
                  value={id}
                  onChange={(e) => window.history.pushState(null, '', '?tender=' + e.target.value)}
                >
                  {[...choices].map(([key, title]) => (
                    <option key={key} value={key}>
                      {title}
                    </option>
                  ))}
                </select>
                <Link href={'/tenders/' + id}>
                  {choices.get(id)} <ArrowUpRight className="inline" size={16} />
                </Link>
              </>
            )}
            <Link className="text-primary" href="/tenders">
              <Search size={16} className="inline" /> Explore tenders
            </Link>
          </div>
          <section className="pane grid gap-2">
            <Building2 />
            <h2>{profile.data.business.name || 'Your business profile'}</h2>
            <p>{profile.data.business.industry}</p>
            <p>
              {profile.complete_sections.length} of {profile.available_sections} sections populated
            </p>
            <Link href="/account/onboarding" className="text-primary">
              Review declarations →
            </Link>
          </section>
        </aside>
        <div key={id} className="min-w-0">
          {id ? (
            prepare ? (
              <PreparationWorkspace tender={id} catalog />
            ) : (
              <EligibilityPanel tender={id} />
            )
          ) : (
            <p className="pane">Open or save a tender to start your review.</p>
          )}
        </div>
      </div>
    </div>
  );
}
export function Desk({ screen, user }: { screen: string; user: UserAccount }) {
  const detailed = ['dashboard', 'eligibility', 'bid-preparation'].includes(screen);
  const result = useQuery({
    queryKey: ['workspace', user.id],
    queryFn: () => accountRequest<DashboardData>('account-dashboard'),
    enabled: detailed,
    retry: false,
    gcTime: 0,
  });
  if (!detailed) return <Opportunities screen={screen} userId={user.id} />;
  return (
    <>
      {result.error && (
        <ErrorState message={result.error.message} onRetry={() => void result.refetch()} />
      )}
      {result.data ? (
        screen === 'dashboard' ? (
          <Overview user={user} data={result.data} />
        ) : (
          <BidDesk data={result.data} prepare={screen === 'bid-preparation'} />
        )
      ) : (
        result.isPending && <LoadingState label="Loading workspace" layout={screen} />
      )}
    </>
  );
}
