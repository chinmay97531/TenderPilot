import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { AnalysisPanel } from '@/features/tenders/analysis-panel';

export default async function TenderAnalysis({
  params,
}: PageProps<'/development/tenders/[id]/analysis'>) {
  const tender = z.uuid().safeParse((await params).id);
  if (!tender.success) notFound();
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link href={'/development/tenders/' + tender.data + '#insights'} className="text-primary">
        Back to tender
      </Link>
      <AnalysisPanel tender={tender.data} />
    </main>
  );
}
