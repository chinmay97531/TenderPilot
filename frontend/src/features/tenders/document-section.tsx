import Link from 'next/link';
import { developmentClient } from './catalog-api';
import { closingDate } from './catalog';
import { canOpen, documents, documentState, type DocumentVersion } from './documents';
import { apiFailure } from '@/lib/api-client';

export function VersionStatus({ version }: { version: DocumentVersion }) {
  return (
    <div className="space-y-1 text-sm text-muted-foreground">
      <p>
        {documentState[version.status]} ·{' '}
        {new Intl.NumberFormat('en-IN').format(version.size_bytes)} bytes
        {version.page_count !== null && ' · ' + version.page_count + ' pages'}
      </p>
      <p>Acquired {closingDate(version.created_at)}</p>
      {version.error_code && <p>Processing result · {version.error_code.replaceAll('_', ' ')}</p>}
    </div>
  );
}

export async function DocumentSection({
  tenderId,
  page = 1,
  expanded = false,
}: {
  tenderId: string;
  page?: number;
  expanded?: boolean;
}) {
  const base = '/development/tenders/' + tenderId + '/documents';
  const get = await developmentClient();
  let data;
  try {
    data = await get('development/tenders/' + tenderId + '/documents?page=' + page, documents);
  } catch (error) {
    return (
      <p role="alert" className="surface p-5">
        {apiFailure(error, 'Local documents are temporarily unavailable.')}
      </p>
    );
  }
  return (
    <section className="surface space-y-4 p-5 sm:p-7">
      <h2 className="text-xl font-semibold">Local documents</h2>
      {data.items.length ? (
        <ul className="divide-y divide-border">
          {data.items.map((document) => {
            const href = base + '/' + document.id;
            return (
              <li className="space-y-2 py-3" key={document.id}>
                <p className="font-semibold break-words">
                  {document.title} · {document.document_type}
                </p>
                {document.latest ? (
                  <>
                    <VersionStatus version={document.latest} />
                    <div className="flex flex-wrap gap-4 text-sm text-primary">
                      <Link href={href}>Versions and extraction</Link>
                      {canOpen(document.latest) && (
                        <>
                          <a
                            href={href + '/' + document.latest.id + '/content'}
                            target="_blank"
                            rel="noreferrer"
                          >
                            View PDF
                          </a>
                          <a href={href + '/' + document.latest.id + '/content?download=1'}>
                            Download PDF
                          </a>
                        </>
                      )}
                    </div>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    {document.reference_state === 'verified'
                      ? 'Verified source reference · PDF not acquired'
                      : 'Discovered reference · verification pending'}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-muted-foreground">No local document records on this page.</p>
      )}
      {!expanded && data.total > data.page_size && (
        <Link className="text-primary" href={base}>
          Browse all {data.total} documents
        </Link>
      )}
      {expanded && (page > 1 || page * data.page_size < data.total) && (
        <nav aria-label="Document pages" className="flex gap-4 text-primary">
          {page > 1 && <Link href={base + '?page=' + (page - 1)}>Previous documents</Link>}
          {page * data.page_size < data.total && (
            <Link href={base + '?page=' + (page + 1)}>Next documents</Link>
          )}
        </nav>
      )}
    </section>
  );
}
