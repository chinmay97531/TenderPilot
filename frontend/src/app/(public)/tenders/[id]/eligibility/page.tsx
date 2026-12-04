import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { readTender } from '@/features/tenders/catalog-api';
import { EligibilityPanel } from '@/features/account/eligibility-panel';
import { ApiError } from '@/lib/api-client';

export default async function Eligibility({
  params,
  searchParams,
}: PageProps<'/tenders/[id]/eligibility'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  const wanted = z.uuid().safeParse((await searchParams).assessment);
  let tender;
  try {
    tender = await readTender(id.data);
  } catch (problem) {
    if (problem instanceof ApiError && problem.status === 404) notFound();
    return (
      <main className="shell py-8" id="main-content">
        <p role="alert">The tender is temporarily unavailable.</p>
      </main>
    );
  }
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link href={'/tenders/' + tender.id} className="text-primary">
        Back to tender
      </Link>
      <h1 className="text-3xl font-semibold">{tender.title}</h1>
      <EligibilityPanel tender={id.data} version={wanted.success ? wanted.data : undefined} />
    </main>
  );
}
