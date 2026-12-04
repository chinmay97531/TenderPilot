import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { developmentClient } from '@/features/tenders/catalog-api';
import { VersionStatus } from '@/features/tenders/document-section';
import { pageNumber, versions } from '@/features/tenders/documents';
import { ApiError, apiFailure } from '@/lib/api-client';

export default async function Versions({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/documents/[document]'>) {
  const keys = z.object({ id: z.uuid(), document: z.uuid() }).safeParse(await params);
  if (!keys.success) notFound();
  const { id, document } = keys.data;
  const base = 'development/tenders/' + id + '/documents/' + document;
  const page = pageNumber((await searchParams).page);
  const get = await developmentClient();
  let result;
  let error;
  try {
    result = await get(base + '/versions?page=' + page, versions);
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 404) notFound();
    error = apiFailure(cause, 'Document versions are temporarily unavailable.');
  }
  return (
    <main id="main-content" className="shell space-y-4 py-8">
      <Link href={'/development/tenders/' + id + '#documents'} className="text-primary">
        Back to tender
      </Link>
      <h1 className="text-3xl font-semibold">Document versions</h1>
      {error && (
        <p role="alert" className="surface p-5">
          {error}
        </p>
      )}
      {result && (
        <>
          <ul className="surface divide-y divide-border">
            {result.items.map((item) => (
              <li className="space-y-2 p-5" key={item.id}>
                <Link
                  className="font-semibold text-primary break-all"
                  href={'/' + base + '/' + item.id}
                >
                  {item.original_filename} · Version {item.version_number}
                </Link>
                <VersionStatus version={item} />
              </li>
            ))}
          </ul>
          {result.items.length === 0 && <p>No versions on this page.</p>}
          <nav aria-label="Version pages" className="flex gap-4 text-primary">
            {page > 1 && <Link href={'/' + base + '?page=' + (page - 1)}>Previous versions</Link>}
            {page * result.page_size < result.total && (
              <Link href={'/' + base + '?page=' + (page + 1)}>Next versions</Link>
            )}
          </nav>
        </>
      )}
    </main>
  );
}
