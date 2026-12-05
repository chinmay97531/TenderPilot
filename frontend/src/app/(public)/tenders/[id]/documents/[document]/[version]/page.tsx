import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { PublishedPage } from '@/features/assistant/published-page';

export default async function Preview({
  params,
  searchParams,
}: PageProps<'/tenders/[id]/documents/[document]/[version]'>) {
  const { id, document, version } = await params;
  if (![id, document, version].every((value) => z.uuid().safeParse(value).success)) notFound();
  const page = z.coerce
    .number()
    .int()
    .min(1)
    .max(1000)
    .catch(1)
    .parse((await searchParams).page);
  return (
    <main className="shell space-y-5 py-8" id="main-content">
      <Link className="text-primary underline" href={'/tenders/' + id}>
        Back to tender
      </Link>
      <h1 className="text-3xl font-semibold">Tender document</h1>
      <PublishedPage path={`assistant/sources/${id}/${document}/${version}`} page={page} />
    </main>
  );
}
