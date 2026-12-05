'use client';

import { useEffect, useState } from 'react';
import { z } from 'zod';
import { assistantRequest } from './client';

export type Scope = {
  mode: 'current' | 'tenders' | 'documents' | 'all';
  tender_ids: string[];
  document_ids: string[];
};

const tender = z.object({
  id: z.uuid(),
  title: z.string(),
  reference_number: z.string(),
  department: z.string().nullable(),
});
const document = z.object({
  id: z.uuid(),
  title: z.string(),
  document_type: z.string(),
  version_number: z.number().int().nullable(),
  searchable: z.boolean(),
});
type Tender = z.infer<typeof tender>;
type Document = z.infer<typeof document>;
const base = '/api/workspace/assistant/sources';
const pageSize = 20;

export function ScopePicker({
  current,
  scope,
  onChange,
}: {
  current: string | null;
  scope: Scope;
  onChange: (scope: Scope) => void;
}) {
  const [draft, setDraft] = useState('');
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const [choices, setChoices] = useState<Tender[]>([]);
  const [opened, setOpened] = useState<Tender | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [documentOffset, setDocumentOffset] = useState(0);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (scope.mode !== 'tenders' && scope.mode !== 'documents') return;
    const abort = new AbortController();
    const url = '?' + new URLSearchParams({ q: query, offset: String(offset) });
    void assistantRequest(base, url, { signal: abort.signal })
      .then((response) => response.json())
      .then((result) => {
        setChoices(z.array(tender).parse(result));
        setPending(false);
      })
      .catch(() => {
        if (abort.signal.aborted) return;
        setError('Tender search is unavailable.');
        setPending(false);
      });
    return () => abort.abort();
  }, [offset, query, scope.mode]);

  useEffect(() => {
    if (!opened) return;
    const abort = new AbortController();
    void assistantRequest(base, '/' + opened.id + '?offset=' + documentOffset, {
      signal: abort.signal,
    })
      .then((response) => response.json())
      .then((result) => setDocuments(z.array(document).parse(result)))
      .catch(() => {
        if (!abort.signal.aborted) setError('Document selection is unavailable.');
      });
    return () => abort.abort();
  }, [documentOffset, opened]);

  function toggle(id: string, title: string) {
    const key = scope.mode === 'documents' ? 'document_ids' : 'tender_ids';
    const selected = scope[key];
    if (!selected.includes(id) && selected.length >= (key === 'tender_ids' ? 5 : 20)) {
      setError(key === 'tender_ids' ? 'Select up to five tenders.' : 'Select up to 20 documents.');
      return;
    }
    setError('');
    setLabels((values) => ({ ...values, [id]: title }));
    onChange({
      ...scope,
      [key]: selected.includes(id) ? selected.filter((value) => value !== id) : [...selected, id],
    });
  }

  const selected = scope.mode === 'tenders' ? scope.tender_ids : scope.document_ids;
  return (
    <fieldset className="space-y-3 rounded-lg border border-border p-3">
      <legend className="px-1 font-medium">Search scope</legend>
      <select
        aria-label="Search scope"
        className="control w-full"
        value={scope.mode}
        onChange={(event) => {
          const mode = event.target.value as Scope['mode'];
          setOpened(null);
          setOffset(0);
          setError('');
          onChange({
            mode,
            tender_ids: mode === 'current' && current ? [current] : [],
            document_ids: [],
          });
        }}
      >
        {current && <option value="current">Current tender</option>}
        <option value="tenders">Selected tenders</option>
        <option value="documents">Selected documents</option>
        <option value="all">All searchable tenders</option>
      </select>
      {(scope.mode === 'tenders' || scope.mode === 'documents') && (
        <>
          <div className="flex flex-wrap gap-2">
            <input
              className="control min-w-0 flex-1"
              type="search"
              aria-label="Find tenders for AI"
              placeholder="Title, reference, department or category"
              maxLength={120}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
            />
            <button
              type="button"
              className="control"
              onClick={() => {
                if (query !== draft.trim() || offset !== 0) setPending(true);
                setQuery(draft.trim());
                setOffset(0);
                setOpened(null);
              }}
            >
              Find tenders
            </button>
          </div>
          <p role="status">{pending ? 'Searching tenders…' : selected.length + ' selected'}</p>
          {!!selected.length && (
            <ul className="flex flex-wrap gap-2">
              {selected.map((id) => (
                <li key={id}>
                  <button
                    type="button"
                    className="control"
                    onClick={() => toggle(id, labels[id] ?? id)}
                  >
                    Remove {labels[id] ?? id}
                  </button>
                </li>
              ))}
              <li>
                <button
                  type="button"
                  className="control"
                  onClick={() => onChange({ ...scope, tender_ids: [], document_ids: [] })}
                >
                  Clear selection
                </button>
              </li>
            </ul>
          )}
          <ul className="max-h-48 space-y-2 overflow-y-auto">
            {choices.map((item) => (
              <li key={item.id}>
                <label className="flex items-center gap-2">
                  {scope.mode === 'tenders' ? (
                    <input
                      type="checkbox"
                      checked={scope.tender_ids.includes(item.id)}
                      onChange={() => toggle(item.id, item.title)}
                    />
                  ) : (
                    <button
                      type="button"
                      className="control"
                      aria-expanded={opened?.id === item.id}
                      aria-label={'Documents for ' + item.title}
                      onClick={() => {
                        setOpened(opened?.id === item.id ? null : item);
                        setDocuments([]);
                        setDocumentOffset(0);
                      }}
                    >
                      Documents
                    </button>
                  )}
                  <span>
                    {item.title} · {item.reference_number}
                    {item.department && ' · ' + item.department}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          {!choices.length && !pending && <p>No matching tenders.</p>}
          <div className="flex gap-2">
            <button
              type="button"
              className="control"
              disabled={!offset}
              onClick={() => setOffset(offset - pageSize)}
            >
              Previous tenders
            </button>
            <button
              type="button"
              className="control"
              disabled={choices.length < pageSize}
              onClick={() => setOffset(offset + pageSize)}
            >
              More tenders
            </button>
          </div>
          {opened && (
            <section className="space-y-2">
              <h3>{opened.reference_number} documents</h3>
              {documents.map((item) => (
                <label className="flex gap-2" key={item.id}>
                  <input
                    type="checkbox"
                    disabled={!item.searchable}
                    checked={scope.document_ids.includes(item.id)}
                    onChange={() => toggle(item.id, item.title)}
                  />
                  {item.title} · {item.document_type} ·{' '}
                  {item.version_number === null ? 'No version' : 'Version ' + item.version_number}
                  {!item.searchable && ' · Not indexed'}
                </label>
              ))}
              {!documents.length && <p>No published documents on this page.</p>}
              <button
                type="button"
                className="control"
                disabled={
                  !documents.some(
                    (item) => item.searchable && !scope.document_ids.includes(item.id),
                  )
                }
                onClick={() => {
                  const items = documents.filter(
                    (item) => item.searchable && !scope.document_ids.includes(item.id),
                  );
                  if (scope.document_ids.length + items.length > 20) {
                    setError('Select up to 20 documents.');
                    return;
                  }
                  setLabels((values) => ({
                    ...values,
                    ...Object.fromEntries(items.map((item) => [item.id, item.title])),
                  }));
                  onChange({
                    ...scope,
                    document_ids: [...scope.document_ids, ...items.map((item) => item.id)],
                  });
                }}
              >
                Select searchable documents on this page
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  className="control"
                  disabled={!documentOffset}
                  onClick={() => setDocumentOffset(documentOffset - pageSize)}
                >
                  Previous documents
                </button>
                <button
                  type="button"
                  className="control"
                  disabled={documents.length < pageSize}
                  onClick={() => setDocumentOffset(documentOffset + pageSize)}
                >
                  More documents
                </button>
              </div>
            </section>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  );
}
