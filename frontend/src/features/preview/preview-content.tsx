import { LogIn, Send, ShieldCheck, Sparkles } from 'lucide-react';
import Link from 'next/link';
import { Button, buttonClass } from '@/components/ui/button';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import { ChecklistPreview, OnboardingPreview, VaultPreview } from './preview-interactions';
import type { PreviewScreen } from './preview-routes';
import { Suspense } from 'react';
import { LatestLoading, LatestTenders } from '@/features/tenders/latest-tenders';
import { CatalogOverview } from '@/features/tenders/catalog-overview';

const opportunities = [
  [
    'Solar equipment supply',
    'Example public works department',
    'Financial capacity and certifications need review',
  ],
  [
    'Water testing services',
    'Example municipal office',
    'Location matches the example business profile',
  ],
  ['IT support renewal', 'Example district office', 'Past contract experience needs verification'],
] as const;

function OpportunityList({ saved = false }: { saved?: boolean }) {
  return (
    <ul className="surface divide-y divide-border">
      {(saved ? opportunities.slice(0, 1) : opportunities).map(([title, source, reason]) => (
        <li key={title} className="grid gap-2 px-5 py-4">
          <div className="min-w-0">
            <p className="font-semibold">{title}</p>
            <p className="text-sm text-muted-foreground">{source}</p>
            <p className="text-sm text-muted-foreground">{reason}</p>
          </div>
          <Link
            href="/preview/eligibility"
            className="inline-flex min-h-11 items-center justify-self-start text-sm font-semibold text-primary hover:underline"
          >
            View example assessment
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Assessment({ audit = false }: { audit?: boolean }) {
  const checks = audit
    ? [
        [
          'Bid security declaration',
          'Critical',
          'Attach the required declaration or confirm the documented exemption.',
        ],
        [
          'Certification dates',
          'Requires verification',
          'Confirm the expiry date against the submission deadline.',
        ],
        ['Latest amendment', 'Passed', 'The sample checklist includes the published amendment.'],
      ]
    : [
        [
          'Technical certificate',
          'Missing information',
          'Provide the applicable technical certificate for review.',
        ],
        [
          'Past work experience',
          'Requires verification',
          'Confirm that the sample work orders match the tender scope.',
        ],
        ['Business registration', 'Satisfied', 'The example registration record is present.'],
      ];
  return (
    <>
      <div className="glass space-y-2 p-5">
        <h2 className="flex gap-2 text-lg font-semibold text-warning">
          <ShieldCheck aria-hidden="true" />
          {audit ? 'Critical items outstanding' : 'Potentially eligible with missing prerequisites'}
        </h2>
        <p className="text-sm text-muted-foreground">
          Illustrative assessment for the sample solar equipment tender. Final eligibility depends
          on the official requirements.
        </p>
      </div>
      <ul className="surface mt-4 divide-y divide-border">
        {checks.map(([title, status, next]) => (
          <li key={title} className="space-y-1 px-5 py-4">
            <p className="font-semibold">{title}</p>
            <p
              className={`text-sm font-medium ${status === 'Critical' ? 'text-destructive' : status === 'Passed' || status === 'Satisfied' ? 'text-success' : 'text-warning'}`}
            >
              {status}
            </p>
            <p className="text-sm text-muted-foreground">{next}</p>
            <p className="text-xs text-muted-foreground">
              Supporting reference · Example tender requirements
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}

function AuthPreview({ registration }: { registration: boolean }) {
  return (
    <div className="grid items-stretch gap-4 lg:grid-cols-2">
      <section className="glass space-y-3 p-6 sm:p-8">
        <h2 className="text-xl font-semibold">
          {registration ? 'Create an account' : 'Sign in to your workspace'}
        </h2>
        <p className="text-muted-foreground">
          Preview of the {registration ? 'registration' : 'sign-in'} form. Account actions are
          unavailable here.
        </p>
        <label className="block space-y-1 text-sm font-medium">
          <span>Work email</span>
          <input type="email" className="control" disabled placeholder="name@example.test" />
        </label>
        <label className="block space-y-1 text-sm font-medium">
          <span>Password</span>
          <input type="password" className="control" disabled placeholder="Password" />
        </label>
        <Button variant="primary" disabled leadingIcon={LogIn}>
          {registration ? 'Create account' : 'Sign in'}
        </Button>
      </section>
      <section className="surface space-y-3 p-6 sm:p-8">
        <h2 className="text-xl font-semibold">Your tender preparation workspace</h2>
        <p className="text-muted-foreground">
          Use one place to organize opportunities, documents, and deadlines.
        </p>
        <Link href="/preview/onboarding" className={buttonClass()}>
          Open onboarding preview
        </Link>
      </section>
    </div>
  );
}

export function PreviewContent({ screen }: { screen: PreviewScreen }) {
  switch (screen) {
    case 'overview':
      return (
        <Suspense fallback={<LatestLoading />}>
          <CatalogOverview />
        </Suspense>
      );
    case 'explore':
      return (
        <div className="space-y-4">
          <Link href="/tenders" className={buttonClass('primary')}>
            Search the full public catalog
          </Link>
          <Suspense fallback={<LatestLoading />}>
            <LatestTenders />
          </Suspense>
        </div>
      );
    case 'recommended':
      return <OpportunityList />;
    case 'saved':
      return <OpportunityList saved />;
    case 'bids':
      return (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="glass space-y-3 p-5">
            <h2 className="text-xl font-semibold">Solar equipment supply</h2>
            <p className="text-muted-foreground">Example submission deadline · 18 Sep 2099</p>
            <p className="text-sm">
              Check the latest amendment and confirm the technical certificate before submitting.
            </p>
            <Link href="/preview/audit" className={buttonClass()}>
              Review the example audit
            </Link>
          </div>
          <ChecklistPreview />
        </div>
      );
    case 'vault':
      return <VaultPreview />;
    case 'eligibility':
    case 'audit':
      return <Assessment audit={screen === 'audit'} />;
    case 'assistant':
      return (
        <section className="surface max-w-3xl p-5">
          <div className="mb-6 flex items-center gap-2 text-sm font-medium text-primary">
            <Sparkles size={17} aria-hidden="true" /> Example conversation · Solar equipment supply
          </div>
          <p className="mb-3 font-medium">Which documents should I gather first?</p>
          <p className="max-w-xl leading-relaxed text-muted-foreground">
            The example checklist prioritizes your technical certificate and bid security
            declaration. Confirm each item against the invitation and the most recent amendment.
          </p>
          <p className="mt-3 text-sm font-medium text-primary">
            Example citation · Tender requirements, section 3
          </p>
          <div className="glass mt-7 flex flex-wrap items-center gap-2 p-3">
            <input
              className="control flex-1"
              aria-label="Example assistant message"
              placeholder="Messaging is unavailable in this prototype"
              disabled
            />
            <Button variant="primary" disabled leadingIcon={Send}>
              Send
            </Button>
          </div>
        </section>
      );
    case 'notifications':
      return (
        <ul className="surface divide-y divide-border">
          <li className="space-y-1 p-5">
            <p className="font-semibold">Example deadline approaching</p>
            <p className="text-sm text-muted-foreground">
              Review the submission checklist for the solar equipment bid.
            </p>
          </li>
          <li className="space-y-1 p-5">
            <p className="font-semibold">Example amendment available</p>
            <p className="text-sm text-muted-foreground">
              Review the revised document requirements in the official notice.
            </p>
          </li>
        </ul>
      );
    case 'profile':
      return (
        <section className="surface max-w-2xl space-y-4 p-5">
          <h2 className="text-xl font-semibold">Example business profile</h2>
          <dl className="grid gap-4 sm:grid-cols-2">
            {[
              ['Applicant', 'Acme Solar Services'],
              ['Business type', 'Small business'],
              ['Operating region', 'Western India'],
              ['Preferred category', 'Energy equipment'],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-sm text-muted-foreground">{label}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          <Link href="/preview/onboarding" className={buttonClass()}>
            Review onboarding example
          </Link>
        </section>
      );
    case 'settings':
      return (
        <section className="surface max-w-xl space-y-4 p-5">
          <h2 className="text-lg font-semibold">Appearance</h2>
          <p className="text-muted-foreground">Choose how TenderPilot looks on this device.</p>
          <ThemeToggle />
          <p className="text-sm text-muted-foreground">
            Account and notification preferences require a live account.
          </p>
        </section>
      );
    case 'login':
    case 'register':
      return <AuthPreview registration={screen === 'register'} />;
    case 'onboarding':
      return <OnboardingPreview />;
  }
}
