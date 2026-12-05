import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { PreparationWorkspace } from '@/features/preparation/workspace';
import { readDevelopmentTender } from '@/features/tenders/catalog-api';

export default async function PreparationPage({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/preparation'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  const report = z.uuid().safeParse((await searchParams).report);
  const tender = await readDevelopmentTender(id.data);
  const home = '/development/tenders/' + id.data;
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <Link
        className="text-primary underline print:hidden"
        href={report.success ? home + '/preparation' : home}
      >
        {report.success ? 'Back to preparation' : 'Back to tender'}
      </Link>
      <h1 className="text-3xl font-semibold">
        {report.success ? 'Bid preparation report' : 'Bid preparation'}
      </h1>
      <p className="text-muted-foreground">{tender.title}</p>
      <PreparationWorkspace tender={id.data} reportId={report.success ? report.data : undefined} />
    </main>
  );
}
