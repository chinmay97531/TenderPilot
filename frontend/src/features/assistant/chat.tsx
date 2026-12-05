'use client';

import Link from 'next/link';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ScopePicker, type Scope } from './scope-picker';
import { z } from 'zod';
import {
  AssistantError,
  assistantRequest,
  conversationSchema,
  jsonRequest,
  messageSchema,
  statusSchema,
  streamAnswer,
  type Answer,
  type Conversation,
  type Message,
} from './client';

const suggested = [
  'Summarize this tender.',
  'What are the eligibility requirements?',
  'What documents do I need?',
  'How much money is required?',
  'What are the major risks?',
  'Can a new business participate?',
];

export function AnswerView({ answer, tender }: { answer: Answer; tender: string }) {
  const [copied, setCopied] = useState('');
  const comparison =
    new Set(answer.citations.map((citation) => citation.tender_id).filter(Boolean)).size > 1;
  const groups = [
    ['Key findings', answer.findings],
    ['Requirements', answer.requirements],
    ['Financial obligations', answer.financial],
    ['Deadlines', answer.deadlines],
  ] as const;
  return (
    <section className="space-y-3">
      <p className="font-semibold capitalize">{answer.status.replaceAll('_', ' ')}</p>
      <p>{answer.answer}</p>
      {!!answer.opportunities?.length && (
        <ul className="space-y-2" aria-label="Catalog results">
          {answer.opportunities.map((item) => (
            <li key={item.id}>
              <Link className="text-primary underline" href={'/tenders/' + item.id}>
                {item.title}
              </Link>
              <p>
                {item.reference_number}
                {item.closes_at &&
                  ' · Closes ' +
                    new Date(item.closes_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) +
                    ' IST'}
              </p>
            </li>
          ))}
        </ul>
      )}
      {groups.map(
        ([label, findings]) =>
          findings.length > 0 && (
            <div key={label}>
              <h3 className="font-medium">{label}</h3>
              <ul className="list-disc space-y-1 pl-5">
                {findings.map((finding) => (
                  <li key={finding.source}>
                    {finding.text} [{finding.source}]
                  </li>
                ))}
              </ul>
            </div>
          ),
      )}
      {comparison && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="text-left font-medium">Evidence by tender</caption>
            <thead>
              <tr>
                <th scope="col">Tender</th>
                <th scope="col">Cited clause</th>
              </tr>
            </thead>
            <tbody>
              {answer.citations.map((citation) => (
                <tr key={citation.id} className="border-b border-border">
                  <th scope="row" className="p-2 font-medium">
                    {citation.tender_title ?? citation.tender_reference}
                  </th>
                  <td className="p-2">
                    {citation.passage} [{citation.id}]
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {answer.missing.length > 0 && <p>Missing evidence · {answer.missing.join(', ')}</p>}
      {answer.conflicts.length > 0 && <p>Conflicting clauses · {answer.conflicts.join(', ')}</p>}
      {answer.citations.length > 0 && (
        <ul aria-label="Source citations" className="space-y-1">
          {answer.citations.map((citation) => (
            <li key={citation.id}>
              <Link
                className="text-primary underline"
                href={
                  (tender ? '/development/tenders/' : '/tenders/') +
                  (tender || citation.tender_id) +
                  '/documents/' +
                  citation.document_id +
                  '/' +
                  citation.version_id +
                  '?page=' +
                  citation.page_start
                }
              >
                [{citation.id}] {citation.tender_title && citation.tender_title + ' · '}
                {citation.tender_reference && citation.tender_reference + ' · '}
                {citation.document_name} · {citation.document_type} · Page {citation.page_start}
                {citation.page_end > citation.page_start ? '–' + citation.page_end : ''}
                {citation.version_number && ' · Version ' + citation.version_number}
                {citation.section && ' · ' + citation.section}
                {citation.outdated && ' · Superseded version'}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {answer.assessment_status && (
        <p>Assessment · {answer.assessment_status.replaceAll('_', ' ')}</p>
      )}
      {answer.preparation_status && (
        <p>Preparation · {answer.preparation_status.replaceAll('_', ' ')}</p>
      )}
      {[...(answer.assessment_sources ?? []), ...(answer.preparation_sources ?? [])].map(
        (source, index) =>
          source.url.startsWith('/development/tenders/' + tender + '/documents/') && (
            <Link
              className="block text-primary underline"
              key={source.url + index}
              href={source.url}
            >
              {source.title} · Page {source.page}
            </Link>
          ),
      )}
      <button
        type="button"
        className="control"
        onClick={() => {
          const content = [
            answer.answer,
            ...groups.flatMap(([, findings]) =>
              findings.map((finding) => finding.text + ' [' + finding.source + ']'),
            ),
          ];
          void navigator.clipboard
            .writeText(content.join('\n'))
            .then(() => setCopied('Response copied.'))
            .catch(() => setCopied('Clipboard access is unavailable.'));
        }}
      >
        Copy response
      </button>
      {copied && <p role="status">{copied}</p>}
      {answer.next_actions.map((action) => (
        <p className="text-muted-foreground" key={action}>
          {action}
        </p>
      ))}
    </section>
  );
}

export function TenderChat({
  tender,
  explain = false,
  catalog = false,
  current = null,
  prepare = false,
}: {
  tender: string;
  explain?: boolean;
  catalog?: boolean;
  current?: string | null;
  prepare?: boolean;
}) {
  const base = catalog
    ? '/api/workspace/assistant/'
    : '/development/tenders/' + tender + '/assistant/data/';
  const [selection, setSelection] = useState<Scope | null>(null);
  const scope = selection?.mode === 'current' && !current ? null : selection;
  const activeScope: Scope =
    scope?.mode === 'current' && current
      ? { ...scope, tender_ids: [current] }
      : (scope ?? {
          mode: current ? 'current' : 'all',
          tender_ids: current ? [current] : [],
          document_ids: [],
        });
  const scopeReady =
    activeScope.mode === 'all' ||
    activeScope.tender_ids.length > 0 ||
    activeScope.document_ids.length > 0;
  const [status, setStatus] = useState<z.output<typeof statusSchema> | null>(null);
  const [list, setList] = useState<Conversation[]>([]);
  const [active, setActive] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState(
    prepare
      ? 'Explain my bid preparation workspace'
      : explain
        ? 'Explain my eligibility assessment'
        : '',
  );
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [prompt, setPrompt] = useState('');
  const [error, setError] = useState('');
  const [offline, setOffline] = useState(false);
  const [signIn, setSignIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(false);
  const [title, setTitle] = useState('');
  const [page, setPage] = useState(0);
  const controller = useRef<AbortController | null>(null);

  function handle(problem: unknown) {
    if (problem instanceof AssistantError && problem.status === 401) setSignIn(true);
    else if (problem instanceof AssistantError && problem.status === 404) setOffline(true);
    else
      setError(
        problem instanceof AssistantError ? problem.message : 'The assistant is unavailable.',
      );
  }

  useEffect(() => {
    const cancel = new AbortController();
    async function initialize() {
      try {
        const result = await assistantRequest(base, 'status', { signal: cancel.signal });
        setStatus(statusSchema.parse(await result.json()));
        const records = await assistantRequest(base, 'conversations', { signal: cancel.signal });
        const history = z.array(conversationSchema).parse(await records.json());
        setList(history);
        if (catalog && history[0]) {
          setActive(history[0].id);
          setTitle(history[0].title);
        }
      } catch (problem) {
        if (!cancel.signal.aborted) handle(problem);
      }
    }
    void initialize();
    return () => {
      cancel.abort();
      controller.current?.abort();
    };
  }, [base, catalog]);

  useEffect(() => {
    if (!active) return;
    const cancel = new AbortController();
    async function read() {
      try {
        const response = await assistantRequest(
          base,
          'conversations/' + active + '/messages?offset=' + page * 40,
          { signal: cancel.signal },
        );
        setMessages(z.array(messageSchema).parse(await response.json()));
      } catch (problem) {
        if (!cancel.signal.aborted) handle(problem);
      }
    }
    void read();
    return () => cancel.abort();
  }, [active, base, page]);

  function select(id: string) {
    setActive(id);
    setPage(0);
    setMessages([]);
    setAnswer(null);
    setPrompt('');
    setTitle(list.find((item) => item.id === id)?.title ?? '');
  }

  async function create() {
    const response = await assistantRequest(base, 'conversations', jsonRequest('POST', {}));
    const entry = conversationSchema.parse(await response.json());
    setList((existing) => [entry, ...existing]);
    select(entry.id);
    setTitle(entry.title);
    return entry.id;
  }

  async function edit(remove: boolean) {
    if (!active) return;
    try {
      const response = await assistantRequest(
        base,
        'conversations/' + active,
        jsonRequest(remove ? 'DELETE' : 'PATCH', remove ? undefined : { title }),
      );
      if (remove) {
        setList((existing) => existing.filter((item) => item.id !== active));
        select('');
      } else {
        const entry = conversationSchema.parse(await response.json());
        setList((existing) => existing.map((item) => (item.id === active ? entry : item)));
      }
    } catch (problem) {
      handle(problem);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || draft.trim().length < 2 || (catalog && !scopeReady)) return;
    const question = draft.trim();
    const cancel = new AbortController();
    controller.current = cancel;
    setBusy(true);
    setError('');
    setAnswer(null);
    setPrompt(question);
    setProgress(false);
    try {
      const id = active || (await create());
      setPrompt(question);
      const response = await assistantRequest(base, 'conversations/' + id + '/messages', {
        ...jsonRequest('POST', { question, ...(catalog ? { scope: activeScope } : {}) }),
        signal: cancel.signal,
      });
      const result = await streamAnswer(response, () => setProgress(true));
      setAnswer(result);
      setPrompt(question);
      setDraft('');
      const records = await assistantRequest(base, 'conversations/' + id + '/messages', {
        signal: cancel.signal,
      });
      setMessages(z.array(messageSchema).parse(await records.json()));
      setAnswer(null);
      setPrompt('');
    } catch (problem) {
      if (cancel.signal.aborted) setError('Generation stopped. You can retry your question.');
      else handle(problem);
    } finally {
      if (controller.current === cancel) controller.current = null;
      setBusy(false);
    }
  }

  if (signIn)
    return (
      <p className="glass p-5">
        Sign in to open your private conversations.{' '}
        <Link
          className="text-primary underline"
          href={
            '/account/login?next=' +
            encodeURIComponent(
              catalog
                ? '/assistant' + (current ? '?tender=' + current : '')
                : '/development/tenders/' + tender + '/assistant',
            )
          }
        >
          Sign in
        </Link>
      </p>
    );
  if (offline)
    return <p className="glass p-5">The tender assistant is disabled or unavailable here.</p>;
  if (!status)
    return <p role={error ? 'alert' : 'status'}>{error || 'Checking assistant availability…'}</p>;
  return (
    <div className="grid gap-5 lg:grid-cols-[16rem_1fr]">
      <aside className="glass h-fit space-y-3 p-4">
        <h2 className="font-semibold">Conversations</h2>
        <button className="control" disabled={busy} onClick={() => void create().catch(handle)}>
          New conversation
        </button>
        <ul className="space-y-2">
          {list.map((entry) => (
            <li key={entry.id}>
              <button
                className="break-words text-left underline"
                disabled={busy}
                aria-current={entry.id === active ? 'true' : undefined}
                onClick={() => select(entry.id)}
              >
                {entry.title}
              </button>
            </li>
          ))}
        </ul>
        {active && (
          <div className="space-y-2">
            <label className="block">
              Conversation title
              <input
                className="control w-full"
                maxLength={100}
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </label>
            <div className="flex flex-wrap gap-2">
              <button
                className="control"
                disabled={busy || !title.trim()}
                onClick={() => void edit(false)}
              >
                Rename
              </button>
              <button className="control" disabled={busy} onClick={() => void edit(true)}>
                Delete
              </button>
            </div>
          </div>
        )}
      </aside>
      <section className="glass min-w-0 space-y-5 p-4 sm:p-6">
        {status.mode === 'mock' && (
          <p className="text-sm text-muted-foreground">
            Offline demonstration · deterministic evidence selection
          </p>
        )}
        <p role="status">
          {status.documents_ready
            ? 'Current documents indexed'
            : 'Documents are not ready for search'}
        </p>
        {active && (page > 0 || messages.length === 40) && (
          <div className="flex gap-2">
            <button
              disabled={busy || page === 0}
              className="control"
              onClick={() => setPage(page - 1)}
            >
              Newer messages
            </button>
            <button
              disabled={busy || messages.length < 40}
              className="control"
              onClick={() => setPage(page + 1)}
            >
              Older messages
            </button>
          </div>
        )}
        <div className="space-y-4" aria-live="polite">
          {messages.map((message) => (
            <article className="surface space-y-3 p-4" key={message.id}>
              <p className="font-medium">{message.question}</p>
              {message.answer ? (
                <AnswerView answer={message.answer} tender={tender} />
              ) : (
                <p>Request {message.status}</p>
              )}
            </article>
          ))}
          {prompt && (
            <article className="surface space-y-3 p-4">
              <p className="font-medium">{prompt}</p>
              {answer ? (
                <AnswerView answer={answer} tender={tender} />
              ) : (
                busy && (
                  <p role="status">
                    {progress ? 'Reviewing tender evidence…' : 'Starting request…'}
                  </p>
                )
              )}
            </article>
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        {!messages.length && !busy && (
          <div className="flex flex-wrap gap-2">
            {(catalog && !current
              ? [
                  'Which tenders close within the next seven days?',
                  'Find tenders for rice supply in Uttar Pradesh',
                  ...suggested.slice(1),
                ]
              : suggested
            ).map((item) => (
              <button className="control text-left" key={item} onClick={() => setDraft(item)}>
                {item}
              </button>
            ))}
          </div>
        )}
        {catalog && <ScopePicker current={current} scope={activeScope} onChange={setSelection} />}
        <form className="space-y-3" onSubmit={(event) => void submit(event)}>
          <label className="block">
            {catalog ? 'Ask about the selected scope' : 'Ask about this tender'}
            <textarea
              className="control block w-full"
              value={draft}
              maxLength={800}
              required
              onChange={(event) => setDraft(event.target.value)}
              rows={3}
            />
          </label>
          <div className="flex gap-2">
            <button
              className="control"
              disabled={busy || draft.trim().length < 2 || (catalog && !scopeReady)}
            >
              {error && draft === prompt ? 'Retry question' : 'Send question'}
            </button>
            {busy && (
              <button type="button" className="control" onClick={() => controller.current?.abort()}>
                Stop generation
              </button>
            )}
          </div>
        </form>
      </section>
    </div>
  );
}
