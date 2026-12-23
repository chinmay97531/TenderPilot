'use client';

import {
  Search,
  FileText,
  ArrowLeft,
  ArrowRight,
  Check,
  Eraser,
  ChevronDown,
  ListFilter,
  X,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { z } from 'zod';
import { assistantRequest } from './client';

export type Scope = {
  mode: 'current' | 'tenders' | 'documents' | 'all';
  tender_ids: string[];
  document_ids: string[];
  labels?: Record<string, string>;
};

const tender = z.object({
  id: z.uuid(),
  title: z.string(),
  reference_number: z.string(),
  department: z.string().nullable(),
  category: z.string().nullish(),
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
  const [expanded, setExpanded] = useState(false);
  const [draft, setDraft] = useState('');
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const [choices, setChoices] = useState<Tender[]>([]);
  const [opened, setOpened] = useState<Tender | null>(null);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [documentOffset, setDocumentOffset] = useState(0);
  const summary = useRef<HTMLElement>(null);
  const bulkRequest = useRef<AbortController | null>(null);
  const [selecting, setSelecting] = useState(false);
  const labels = scope.labels ?? {};
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (!expanded || (scope.mode !== 'tenders' && scope.mode !== 'documents')) return;
    const abort = new AbortController();
    const url = '?' + new URLSearchParams({ q: query, offset: String(offset) });
    void assistantRequest(base, url, { signal: abort.signal })
      .then((response) => response.json())
      .then((result) => {
        if (abort.signal.aborted) return;
        setChoices(z.array(tender).parse(result));
        setPending(false);
      })
      .catch(() => {
        if (abort.signal.aborted) return;
        setError('Tender search is unavailable.');
        setPending(false);
      });
    return () => abort.abort();
  }, [expanded, offset, query, scope.mode]);

  useEffect(() => {
    if (!expanded || !opened) return;
    const abort = new AbortController();
    void assistantRequest(base, '/' + opened.id + '?offset=' + documentOffset, {
      signal: abort.signal,
    })
      .then((response) => response.json())
      .then((result) => {
        if (!abort.signal.aborted) setDocuments(z.array(document).parse(result));
      })
      .catch(() => {
        if (!abort.signal.aborted) setError('Document selection is unavailable.');
      });
    return () => abort.abort();
  }, [documentOffset, expanded, opened]);

  useEffect(() => () => bulkRequest.current?.abort(), []);

  async function selectTenderDocuments(tenderId: string) {
    if (bulkRequest.current) return;
    const cancel = new AbortController();
    bulkRequest.current = cancel;
    setSelecting(true);
    setError('');
    const selected = new Set(scope.document_ids);
    const names = { ...labels };
    try {
      for (let page = 0; page < 10; page++) {
        const result = await assistantRequest(base, '/' + tenderId + '?offset=' + page * pageSize, {
          signal: cancel.signal,
        });
        const records = z.array(document).parse(await result.json());
        if (cancel.signal.aborted) return;
        for (const item of records) {
          if (!item.searchable) continue;
          selected.add(item.id);
          names[item.id] = item.title;
        }
        if (selected.size > 20) {
          setError(
            'This tender exceeds the remaining document limit. Select documents individually.',
          );
          return;
        }
        if (records.length < pageSize) {
          if (selected.size === scope.document_ids.length)
            setError('No additional searchable documents.');
          else onChange({ ...scope, document_ids: [...selected], labels: names });
          return;
        }
      }
      setError('This tender has more pages. Select documents individually.');
    } catch {
      if (!cancel.signal.aborted) setError('Could not select searchable documents.');
    } finally {
      bulkRequest.current = null;
      if (!cancel.signal.aborted) setSelecting(false);
    }
  }

  function toggle(id: string, title: string) {
    const key = scope.mode === 'documents' ? 'document_ids' : 'tender_ids';
    const selected = scope[key];
    if (!selected.includes(id) && selected.length >= (key === 'tender_ids' ? 5 : 20)) {
      setError(key === 'tender_ids' ? 'Select up to five tenders.' : 'Select up to 20 documents.');
      return;
    }
    setError('');
    onChange({
      ...scope,
      labels: { ...labels, [id]: title },
      [key]: selected.includes(id) ? selected.filter((value) => value !== id) : [...selected, id],
    });
  }

  function find() {
    if (query !== draft.trim() || offset !== 0) setPending(true);
    setQuery(draft.trim());
    setOffset(0);
    setOpened(null);
  }

  const selected =
    scope.mode === 'tenders'
      ? scope.tender_ids
      : scope.mode === 'documents'
        ? scope.document_ids
        : [];
  const label = {
    current: 'Current tender',
    tenders: 'Selected tenders',
    documents: 'Selected documents',
    all: 'All searchable tenders',
  }[scope.mode];

  return (
    <div className="assistant-scope">
      <details open={expanded} onToggle={(event) => setExpanded(event.currentTarget.open)}>
        <summary className="assistant-scope-trigger" ref={summary}>
          <ListFilter size={16} aria-hidden="true" />
          <span>
            {label}
            {selected.length ? ' · ' + selected.length : ''}
          </span>
          <ChevronDown size={16} aria-hidden="true" />
        </summary>
        <fieldset className="assistant-scope-panel" disabled={selecting}>
          <legend className="sr-only">Search scope</legend>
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
          {scope.mode === 'all' && (
            <p className="text-sm text-muted-foreground">
              Searches authorized indexed content and published tender metadata in TenderPilot.
            </p>
          )}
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
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
                      event.preventDefault();
                      find();
                    }
                  }}
                />
                <button type="button" className="control" onClick={find}>
                  <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Find tenders
                </button>
              </div>
              <p role="status">{pending ? 'Searching tenders…' : selected.length + ' selected'}</p>
              <ul className="max-h-48 space-y-2 overflow-y-auto">
                {choices.map((item) => (
                  <li key={item.id} className="assistant-scope-result">
                    <div className="flex items-start gap-2">
                      {scope.mode === 'tenders' ? (
                        <input
                          aria-label={item.title}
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
                          <FileText
                            size={16}
                            strokeWidth={1.8}
                            aria-hidden
                            className="action-glyph"
                          />
                          Documents
                        </button>
                      )}
                      <span>
                        <span className="block font-medium">{item.title}</span>
                        <small className="block text-muted-foreground">
                          {[item.reference_number, item.category, item.department]
                            .filter(Boolean)
                            .join(' · ')}
                        </small>
                      </span>
                    </div>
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
                  <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Previous tenders
                </button>
                <button
                  type="button"
                  className="control"
                  disabled={choices.length < pageSize}
                  onClick={() => setOffset(offset + pageSize)}
                >
                  <ArrowRight size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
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
                      {item.version_number === null
                        ? 'No version'
                        : 'Version ' + item.version_number}
                      {!item.searchable && ' · Not indexed'}
                    </label>
                  ))}
                  {!documents.length && <p>No published documents on this page.</p>}
                  <button
                    type="button"
                    className="control"
                    onClick={() => void selectTenderDocuments(opened.id)}
                  >
                    <Search size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                    {selecting ? 'Selecting documents…' : 'Select all searchable documents'}
                  </button>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="control"
                      disabled={!documentOffset}
                      onClick={() => setDocumentOffset(documentOffset - pageSize)}
                    >
                      <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      Previous documents
                    </button>
                    <button
                      type="button"
                      className="control"
                      disabled={documents.length < pageSize}
                      onClick={() => setDocumentOffset(documentOffset + pageSize)}
                    >
                      <FileText size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      More documents
                    </button>
                  </div>
                </section>
              )}
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <button
            type="button"
            className="control"
            onClick={() => {
              setExpanded(false);
              summary.current?.focus();
            }}
          >
            <Check size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
            Done
          </button>
        </fieldset>
      </details>
      {!!selected.length && (
        <ul className="assistant-chips" aria-label="Selected sources">
          {selected.map((id) => (
            <li key={id}>
              <button
                type="button"
                disabled={selecting}
                aria-label={'Remove ' + (labels[id] ?? id)}
                onClick={() => toggle(id, labels[id] ?? id)}
              >
                <span>{labels[id] ?? id}</span>
                <X size={13} aria-hidden="true" />
              </button>
            </li>
          ))}
          <li>
            <button
              type="button"
              onClick={() => onChange({ ...scope, tender_ids: [], document_ids: [] })}
            >
              <Eraser size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
              Clear all
            </button>
          </li>
        </ul>
      )}
    </div>
  );
}
