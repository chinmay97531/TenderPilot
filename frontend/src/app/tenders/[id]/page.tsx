import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import {
  closingDate,
  money,
  publishedDate,
  readTender,
  statusLabels,
} from '@/features/tenders/catalog';
import { ApiError } from '@/lib/api-client';

export default async function TenderPage({ params }: PageProps<'/tenders/[id]'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();

  let tender;
  try {
    tender = await readTender(id.data);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  const fields = [
    ['Status', statusLabels[tender.status]],
    ['Published', publishedDate(tender.published_on)],
    ['Submission deadline', closingDate(tender.closes_at)],
    ['Estimated value', money(tender.estimated_value)],
    ['Earnest money deposit', money(tender.emd)],
    ['Procuring organization', tender.organization ?? 'Unavailable'],
    ['Department', tender.department ?? 'Unavailable'],
    ['Location', [tender.city, tender.state].filter(Boolean).join(', ') || 'Unavailable'],
    ['Category', tender.category ?? 'Unavailable'],
    [
      'MSME exemption',
      tender.msme_exemption === null
        ? 'Check official tender documents'
        : tender.msme_exemption
          ? 'Published as available'
          : 'Published as unavailable',
    ],
  ];
  const linkStyle = 'font-medium text-primary underline underline-offset-4';

  return (
    <main className="mx-auto max-w-5xl space-y-8 px-6 py-10 sm:px-10">
      <Link href="/tenders" className={linkStyle}>
        Explore tenders
      </Link>
      <header className="space-y-3">
        <p className="break-all text-sm font-medium text-muted-foreground">
          {tender.source_name} · {tender.reference_number}
        </p>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{tender.title}</h1>
        {tender.description && <p className="text-muted-foreground">{tender.description}</p>}
        <p className="text-muted-foreground">
          Verify eligibility, technical specifications, and bid terms in the official notice and its
          amendments.
        </p>
      </header>
      <section
        aria-labelledby="overview"
        className="rounded-xl border border-border bg-card p-5 sm:p-7"
      >
        <h2 id="overview" className="text-xl font-semibold">
          Published tender information
        </h2>
        <dl className="mt-5 grid gap-5 sm:grid-cols-2">
          {fields.map(([label, value]) => (
            <div key={label}>
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="mt-1 font-medium">{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Official documents</h2>
        {tender.documents.length ? (
          <ul className="list-inside list-disc space-y-2">
            {tender.documents.map((doc) => (
              <li key={doc.url}>
                <a href={doc.url} className={linkStyle}>
                  {doc.title}
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">
            No document links were available in the imported notice.
          </p>
        )}
      </section>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">Corrigenda and amendments</h2>
        {tender.corrigenda.length ? (
          <ul className="list-inside list-disc space-y-2">
            {tender.corrigenda.map((item) => (
              <li key={item.url}>
                <a href={item.url} className={linkStyle}>
                  {item.title}
                </a>
                {item.published_on && <span> · {publishedDate(item.published_on)}</span>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">
            Check the official source for the latest amendments.
          </p>
        )}
      </section>
      <footer className="space-y-2 border-t border-border pt-5">
        <p className="flex flex-wrap gap-x-5 gap-y-2">
          <a href={tender.official_url} className={linkStyle}>
            View tender on {tender.source_name}
          </a>
          <a href={tender.listing_url} className={linkStyle}>
            Issuer’s published listing
          </a>
        </p>
        <p className="text-sm text-muted-foreground">
          Imported {closingDate(tender.last_synced_at)}
        </p>
      </footer>
    </main>
  );
}
