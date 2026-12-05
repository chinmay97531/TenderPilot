import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { PreparationWorkspace } from '@/features/preparation/workspace';

export default async function Page({
  params,
  searchParams,
}: PageProps<'/tenders/[id]/preparation'>) {
  const tender = z.uuid().safeParse((await params).id);
  if (!tender.success) notFound();
  const report = z.uuid().safeParse((await searchParams).report);
  const root = '/tenders/' + tender.data;
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link
        className="text-primary underline print:hidden"
        href={report.success ? root + '/preparation' : root}
      >
        {report.success ? 'Back to preparation' : 'Back to tender'}
      </Link>
      <h1 className="text-3xl font-semibold">
        {report.success ? 'Bid preparation report' : 'Bid preparation'}
      </h1>
      <PreparationWorkspace
        tender={tender.data}
        catalog
        reportId={report.success ? report.data : undefined}
      />
    </main>
  );
}
