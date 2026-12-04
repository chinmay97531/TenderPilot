import { notFound } from 'next/navigation';
import { z } from 'zod';
import { DocumentSection } from '@/features/tenders/document-section';
import { pageNumber } from '@/features/tenders/documents';
import { developmentClient } from '@/features/tenders/catalog-api';
import { indexStats } from '@/features/tenders/retrieval-schema';
import { SearchPanel } from '@/features/tenders/retrieval-panel';
import { ApiError } from '@/lib/api-client';

export default async function Documents({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/documents'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  const get = await developmentClient();
  let stats;
  let indexError = false;
  try {
    stats = await get('development/tenders/' + id.data + '/index/stats', indexStats);
  } catch (error) {
    indexError = !(error instanceof ApiError && error.status === 404);
  }
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      {indexError && <p role="alert">Document indexing status is unavailable.</p>}
      {stats && (
        <SearchPanel
          tender={id.data}
          ready={stats.jobs.ready ?? 0}
          pending={
            (stats.jobs.queued ?? 0) + (stats.jobs.chunking ?? 0) + (stats.jobs.embedding ?? 0)
          }
        />
      )}
      <DocumentSection tenderId={id.data} page={pageNumber((await searchParams).page)} expanded />
    </main>
  );
}
