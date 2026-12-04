import { notFound } from 'next/navigation';
import { z } from 'zod';
import { DocumentSection } from '@/features/tenders/document-section';
import { pageNumber } from '@/features/tenders/documents';

export default async function Documents({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/documents'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  return (
    <main id="main-content" className="shell py-8">
      <DocumentSection tenderId={id.data} page={pageNumber((await searchParams).page)} expanded />
    </main>
  );
}
