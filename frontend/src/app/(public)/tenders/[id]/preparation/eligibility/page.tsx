import { PageHeading } from '@/components/ui/workspace';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { LocalEligibility } from '@/features/tenders/local-eligibility';

export default async function Page({ params }: PageProps<'/tenders/[id]/preparation/eligibility'>) {
  const tender = z.uuid().safeParse((await params).id);
  if (!tender.success) notFound();
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link className="text-primary underline" href={'/tenders/' + tender.data + '/preparation'}>
        Back to preparation
      </Link>
      <PageHeading className="glass workspace-welcome" title="Eligibility for bid preparation" />
      <LocalEligibility tender={tender.data} catalog />
    </main>
  );
}
