import Link from 'next/link';
import type { ProfileView, Tender } from './types';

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
export type RecommendationItem = {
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
    <Link className="text-primary hover:underline" href={base + tender.id}>
      {tender.title}
    </Link>
  );
}

export function WorkspaceHome({ data, demo = false }: { data: DashboardData; demo?: boolean }) {
  const tenderBase = demo ? '/development/tenders/' : '/tenders/';
  const stale = data.assessments.filter((item) => item.stale);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <section className="glass space-y-2 p-5">
        <h2 className="text-xl font-semibold">Business profile</h2>
        <p>
          {data.profile.complete_sections.length} of {data.profile.available_sections} sections
          contain information.
        </p>
        {demo && <p>Use fictional business details only.</p>}
        <Link className="text-primary underline" href="/account/onboarding">
          {data.profile.data.completed ? 'Edit profile' : 'Continue onboarding'}
        </Link>
      </section>
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Notifications</h2>
        <p>{data.unread} unread</p>
        {!data.notices.length && (
          <p className="text-sm text-muted-foreground">No alerts yet. Save a search or a tender.</p>
        )}
        <ul>
          {data.notices.map((notice) => (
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
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Recommended tenders</h2>
        <p className="text-sm text-muted-foreground">
          Relevance compares your interests with the notice. It is not a chance of winning.
        </p>
        {!data.recommendations.length && (
          <p className="text-sm text-muted-foreground">
            Add categories, locations, or capabilities to see matching public tenders.
          </p>
        )}
        <ul className="space-y-3">
          {data.recommendations.map((item) => (
            <li key={item.tender.id}>
              <TenderLink tender={item.tender} base={tenderBase} />
              <ul>
                {item.reasons.map((reason) => (
                  <li className="text-sm" key={reason}>
                    {reason}
                  </li>
                ))}
              </ul>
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
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Saved tenders</h2>
        {!data.saved.length && (
          <p className="text-sm text-muted-foreground">No public tenders saved.</p>
        )}
        <ul className="space-y-3">
          {data.saved.map((item) => (
            <li key={item.tender.id}>
              <TenderLink tender={item.tender} base={tenderBase} />
              <p className="text-sm">{item.tender.status ?? 'Status unavailable'}</p>
              <p className="text-sm">{eligibilityCopy[item.eligibility]}</p>
              <p className="text-sm">{preparationCopy[item.preparation]}</p>
            </li>
          ))}
        </ul>
      </section>
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Upcoming deadlines</h2>
        {!data.upcoming.length && (
          <p className="text-sm text-muted-foreground">
            No upcoming deadlines from your saved tenders.
          </p>
        )}
        <ul>
          {data.upcoming.map((tender) => (
            <li key={tender.id}>
              <TenderLink tender={tender} base={tenderBase} />
            </li>
          ))}
        </ul>
      </section>
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Saved searches</h2>
        {!data.searches.length && (
          <p className="text-sm text-muted-foreground">
            Save a keyword or location to watch new public tenders.
          </p>
        )}
        <ul>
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
        <section className="surface space-y-2 p-5">
          <h2 className="text-xl font-semibold">Recently viewed tenders</h2>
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
      <section className="surface space-y-2 p-5">
        <h2 className="text-xl font-semibold">Preparation</h2>
        {!data.preparations.length && (
          <p className="text-sm text-muted-foreground">No active preparation workspaces.</p>
        )}
        <ul>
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
      <section className="surface space-y-2 p-5 md:col-span-2">
        <h2 className="text-xl font-semibold">Eligibility assessments requiring review</h2>
        {!stale.length && (
          <p className="text-sm text-muted-foreground">No assessments currently need review.</p>
        )}
        <ul>
          {stale.map((item) => (
            <li key={item.assessment_id}>
              <Link
                className="text-primary underline"
                href={tenderBase + item.tender_id + '/eligibility'}
              >
                {item.tender_title}
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
