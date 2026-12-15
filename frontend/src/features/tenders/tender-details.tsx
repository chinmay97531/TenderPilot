import { CalendarClock, FileText, Landmark, Sparkles } from 'lucide-react';
import { BidderGlossary } from '@/features/account/bidder-guide';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { buttonClass } from '@/components/ui/button';
import {
  closingDate,
  formatQuantity,
  money,
  publishedDate,
  tenderKind,
} from '@/features/tenders/catalog';
import { disclosed, remainingTime, TenderStatus } from '@/features/tenders/tender-entry';
import { ApiError, apiFailure } from '@/lib/api-client';
import { readDevelopmentTender, readTender } from '@/features/tenders/catalog-api';
import { TenderActions } from './tender-actions';
import { DocumentSection } from './document-section';
import { Suspense } from 'react';
import { ErrorState } from '@/components/ui/error-state';
import { demoDisabled } from '@/lib/development-auth';

const sections = [
  ['overview', 'Overview'],
  ['eligibility', 'Eligibility'],
  ['documents', 'Documents'],
  ['corrigenda', 'Corrigenda'],
  ['insights', 'AI insights'],
];

const sectionClass = 'glass workspace-panel space-y-3';
const linkStyle =
  'inline-flex min-h-11 items-center gap-2 font-medium text-primary hover:underline';

export async function TenderDetails({
  tenderId,
  development = false,
}: {
  tenderId: string;
  development?: boolean;
}) {
  const base = development ? '/development/tenders' : '/tenders';
  const demo = development && !demoDisabled();
  const id = z.uuid().safeParse(tenderId);
  if (!id.success) notFound();

  let tender;
  try {
    tender = await (development ? readDevelopmentTender : readTender)(id.data);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    return (
      <main id="main-content" className="shell py-10">
        <section className="surface space-y-3 p-6">
          <h1 className="text-xl font-semibold">Tender details</h1>
          <ErrorState
            message={apiFailure(error, 'Tender information is temporarily unavailable.')}
          />
          <a className={linkStyle} href={base + '/' + id.data}>
            Reload tender
          </a>
        </section>
      </main>
    );
  }

  const kind = tenderKind(tender);
  const remaining = remainingTime(tender);
  const flagLabel = (flag: boolean | null) =>
    flag === null ? 'Not disclosed' : flag ? 'Yes' : 'No';
  const timeline = [
    ...(tender.published_on ? [['Published', publishedDate(tender.published_on)]] : []),
    [
      'Starts',
      tender.starts_at
        ? closingDate(tender.starts_at)
        : tender.starts_on
          ? publishedDate(tender.starts_on)
          : 'Not disclosed',
    ],
    ['Closes', tender.closes_at ? closingDate(tender.closes_at) : 'Not disclosed'],
  ];
  const summary = [
    ...(development
      ? [
          ['BOQ indicator', flagLabel(tender.is_boq)],
          ['Custom bid indicator', flagLabel(tender.is_custom)],
          ['Global tender indicator', flagLabel(tender.is_global)],
          ['High-value indicator', flagLabel(tender.is_high_value)],
        ]
      : []),
    ['Ministry', disclosed(tender.ministry)],
    ['Quantity', tender.quantity === null ? 'Not disclosed' : formatQuantity(tender.quantity)],
    ['Parent bid reference', disclosed(tender.parent_reference)],
    ['Organization', disclosed(tender.organization)],
    ['Department', disclosed(tender.department)],

    ['Location', disclosed([tender.city, tender.state].filter(Boolean).join(', '))],
    ['Category', disclosed(tender.category)],
    ['Tender type', kind === 'R' ? 'Reverse auction' : kind === 'B' ? 'Bid' : 'Not disclosed'],
    [
      'MSME exemption',
      tender.msme_exemption === null
        ? 'Check the official tender documents'
        : tender.msme_exemption
          ? 'Published as available'
          : 'Published as unavailable',
    ],
  ];

  return (
    <main id="main-content" className="shell space-y-6 pt-8 pb-14">
      <nav
        aria-label="Breadcrumb"
        className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground"
      >
        <Link href={demo ? '/development' : '/'} className="hover:text-primary">
          Home
        </Link>
        <span aria-hidden="true">/</span>
        <Link href={base} className="hover:text-primary">
          Explore tenders
        </Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page" className="break-all font-mono">
          {tender.reference_number}
        </span>
      </nav>
      <header className="glass tender-header space-y-3 p-5 sm:p-7">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <span className="rounded-md bg-muted px-2.5 py-1 font-mono text-sm text-primary break-all">
            {tender.source_name} · {tender.reference_number}
          </span>
          <TenderStatus status={tender.status} />
        </div>
        <h1 className="max-w-4xl text-[clamp(1.65rem,3vw,2.12rem)] leading-tight font-semibold tracking-tight break-words">
          {tender.title}
        </h1>
        {(tender.organization || tender.department) && (
          <p className="flex items-center gap-2 text-muted-foreground">
            <Landmark size={18} className="shrink-0 text-primary" aria-hidden="true" />
            {[tender.organization, tender.department].filter(Boolean).join(' · ')}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {!development && (
            <>
              <TenderActions tender={tender.id} />
              <Link className={buttonClass('secondary')} href={'/assistant?tender=' + tender.id}>
                <Sparkles size={16} aria-hidden="true" /> Ask AI
              </Link>
            </>
          )}
        </div>
      </header>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <aside
          aria-labelledby="submission"
          className="glass tender-summary p-4 sm:p-5 lg:sticky lg:top-[4.75rem] lg:col-start-2 lg:row-start-1"
        >
          <h2 id="submission" className="flex items-center gap-2 text-lg font-semibold">
            <CalendarClock size={20} className="text-primary" aria-hidden="true" />{' '}
            {kind === 'R' ? 'Auction deadline' : 'Submission'}
          </h2>
          <dl className="mt-4 space-y-3 text-sm">
            {timeline.map(([label, date]) => (
              <div key={label} className="timeline">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="font-semibold">{date}</dd>
                {label === 'Closes' && remaining && <dd className="text-primary">{remaining}</dd>}
              </div>
            ))}
          </dl>
          <dl className="mt-3 grid grid-cols-2 gap-3 border-t border-border pt-3 text-sm">
            <div>
              <dt className="text-muted-foreground">Estimated value</dt>
              <dd className="mt-1 font-medium">
                {tender.estimated_value === null ? 'Not disclosed' : money(tender.estimated_value)}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Earnest money deposit</dt>
              <dd className="mt-1 font-medium">
                {tender.emd === null ? 'Not disclosed' : money(tender.emd)}
              </dd>
            </div>
          </dl>
          {demo ? (
            <Link
              href={base + '/' + tender.id + '/documents'}
              className={buttonClass('primary', 'mt-5 w-full')}
            >
              Search synthetic evidence
            </Link>
          ) : (
            <>
              <a href={tender.official_url} className={buttonClass('primary', 'mt-5 w-full')}>
                {new URL(tender.official_url).pathname === '/'
                  ? 'Visit ' + tender.source_name
                  : 'View tender on ' + tender.source_name}
              </a>
              <a href={tender.listing_url} className={linkStyle}>
                Issuer’s published listing
              </a>
            </>
          )}
          <p className="mt-1 text-sm text-muted-foreground">
            Imported {closingDate(tender.last_synced_at)}
          </p>
        </aside>

        <div className="min-w-0 space-y-4 lg:col-start-1 lg:row-start-1">
          <nav aria-label="On this page" className="glass tender-section-nav flex gap-x-4 px-4">
            {sections
              .filter(([anchor]) => !demo || anchor !== 'insights')
              .map(([anchor, name]) => (
                <a key={anchor} href={'#' + anchor} className={linkStyle}>
                  {name}
                </a>
              ))}
          </nav>
          <section id="overview" className={sectionClass} aria-labelledby="overview-heading">
            <h2 id="overview-heading" className="text-xl font-semibold">
              Tender at a glance
            </h2>
            <dl className="grid gap-3 text-sm">
              <div>
                <dt className="text-muted-foreground">What is required?</dt>
                <dd className="font-medium">
                  {tender.category || tender.title}
                  {tender.quantity !== null && ' · Quantity ' + formatQuantity(tender.quantity)}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Who can apply?</dt>
                <dd>
                  <a href="#eligibility" className="text-primary underline">
                    Review eligibility and exemptions
                  </a>
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">What documents do I need?</dt>
                <dd>
                  <a href="#documents" className="text-primary underline">
                    Check the notice and attachments
                  </a>
                </dd>
              </div>
            </dl>
            <details className="border-t border-border">
              <summary className="py-3 font-medium">Full requirements and buyer details</summary>
              {tender.description && (
                <p className="leading-relaxed text-muted-foreground break-words">
                  {tender.description}
                </p>
              )}
              <dl className="grid gap-4 sm:grid-cols-2">
                {tender.parent && (
                  <div>
                    <dt className="text-muted-foreground">Resolved parent bid</dt>
                    <dd>
                      <Link className={linkStyle} href={base + '/' + tender.parent.id}>
                        {tender.parent.reference_number}
                      </Link>
                    </dd>
                  </div>
                )}
                {summary.map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-sm text-muted-foreground">{label}</dt>
                    <dd className="mt-1 font-medium break-words">{value}</dd>
                  </div>
                ))}
              </dl>
            </details>
          </section>
          {tender.reverse_auctions.length > 0 && (
            <section className={sectionClass}>
              <h2 className="text-xl font-semibold">Related reverse auctions</h2>
              <ul>
                {tender.reverse_auctions.map((relation) => (
                  <li key={relation.id}>
                    <Link href={base + '/' + relation.id} className={linkStyle}>
                      {relation.reference_number}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section id="eligibility" className={sectionClass} aria-labelledby="eligibility-heading">
            <h2 id="eligibility-heading" className="text-xl font-semibold">
              Can I bid for this tender?
            </h2>
            {!development && (
              <div className="flex flex-wrap gap-3">
                <Link className={linkStyle} href={'/tenders/' + tender.id + '/eligibility'}>
                  Check personal eligibility
                </Link>
                <Link className={linkStyle} href={'/tenders/' + tender.id + '/preparation'}>
                  Bid preparation
                </Link>
              </div>
            )}
            <p className="leading-relaxed text-muted-foreground">
              {demo
                ? 'Review fictional bid terms and assess the supplied bidder profile against reviewed PDF evidence.'
                : 'Review eligibility, required documents, technical specifications, and bid terms in the official notice and its amendments.'}
            </p>
            <BidderGlossary />
            <a href="#documents" className={linkStyle}>
              Review published documents
            </a>
          </section>
          <section id="documents" className={sectionClass} aria-labelledby="documents-heading">
            <h2 id="documents-heading" className="flex items-center gap-2 text-lg font-semibold">
              <FileText size={18} className="text-primary" aria-hidden="true" />
              {demo ? 'Synthetic evidence' : 'Official documents'}
            </h2>
            {tender.documents.length ? (
              <ul className="workspace-rows">
                {tender.documents.map((doc) => (
                  <li key={doc.url}>
                    <a
                      href={demo ? base + '/' + tender.id + '/documents' : doc.url}
                      className={linkStyle}
                    >
                      <FileText size={17} className="shrink-0" aria-hidden="true" />
                      {doc.title}
                      <span className="text-sm text-muted-foreground">· Linked</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-muted-foreground">
                No verified source links are available for this notice.
              </p>
            )}
          </section>
          {development && (
            <Suspense
              fallback={
                <p className="surface p-5" role="status">
                  Loading local documents…
                </p>
              }
            >
              <Link className="text-primary underline" href={base + '/' + id.data + '/assistant'}>
                Tender assistant
              </Link>
              <Link className="text-primary underline" href={base + '/' + id.data + '/eligibility'}>
                Personal eligibility
              </Link>
              <Link className="text-primary underline" href={base + '/' + id.data + '/preparation'}>
                Bid preparation
              </Link>
              <DocumentSection tenderId={id.data} />
            </Suspense>
          )}
          <section id="corrigenda" className={sectionClass} aria-labelledby="corrigenda-heading">
            <h2 id="corrigenda-heading" className="text-xl font-semibold">
              Corrigenda and amendments
            </h2>
            {tender.corrigenda.length ? (
              <ul className="workspace-rows">
                {tender.corrigenda.map((item) => (
                  <li key={item.url}>
                    <a
                      href={demo ? base + '/' + tender.id + '/documents' : item.url}
                      className={linkStyle}
                    >
                      {item.title}
                    </a>
                    {item.published_on && (
                      <span className="ml-2 text-sm text-muted-foreground">
                        {publishedDate(item.published_on)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-muted-foreground">
                {demo
                  ? 'No synthetic amendment has been added yet.'
                  : 'Check the official source for the latest amendments.'}
              </p>
            )}
          </section>
          {!demo && (
            <section
              id="insights"
              className="glass space-y-2 p-5 sm:p-7"
              aria-labelledby="insights-heading"
            >
              <h2 id="insights-heading" className="flex items-center gap-2 text-xl font-semibold">
                <Sparkles size={19} className="text-primary" aria-hidden="true" /> AI insights
              </h2>
              <p className="text-sm text-muted-foreground">
                AI guidance cannot guarantee eligibility. Verify each requirement in the official
                notice.
              </p>
              {development ? (
                <Link className={linkStyle} href={base + '/' + id.data + '/analysis'}>
                  Open AI tender intelligence
                </Link>
              ) : (
                <Link className={linkStyle} href={'/assistant?tender=' + tender.id}>
                  Ask AI about this tender
                </Link>
              )}
            </section>
          )}
        </div>
      </div>
    </main>
  );
}
