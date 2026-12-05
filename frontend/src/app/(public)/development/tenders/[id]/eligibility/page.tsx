import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { LocalEligibility } from '@/features/tenders/local-eligibility';
import { readDevelopmentTender } from '@/features/tenders/catalog-api';

export default async function EligibilityPage({
  params,
}: PageProps<'/development/tenders/[id]/eligibility'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  const tender = await readDevelopmentTender(id.data);
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link className="text-primary underline" href={'/development/tenders/' + id.data}>
        Back to tender
      </Link>
      <h1 className="text-3xl font-semibold">Personal eligibility</h1>
      <p className="text-muted-foreground">{tender.title}</p>
      <LocalEligibility tender={id.data} />
    </main>
  );
}
