'use client';

import {
  MessageCircle,
  History,
  Pencil,
  Trash2,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Copy,
  Files,
  Maximize2,
  Minimize2,
  Plus,
  RefreshCw,
  Square,
  X,
} from 'lucide-react';
import { LoadingState } from '@/components/ui/loading-state';
import Link from 'next/link';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useContext } from 'react';
import { UserAvatar, WorkspaceUser } from '@/features/account/avatar';
import { AssistantMark } from '@/components/ui/brand-logo';
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from 'react';
import { accountRequest } from '@/features/account/client';
import { signInPath } from '@/features/account/routes';
import type { UserAccount } from '@/features/account/types';
import { useAssistantSession } from './session';
import { PublishedPage } from './published-page';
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

const historyMedia = '(min-width: 900px)';
function subscribeToWideScreen(update: () => void) {
  if (!window.matchMedia) return () => undefined;
  const media = window.matchMedia(historyMedia);
  media.addEventListener('change', update);
  return () => media.removeEventListener('change', update);
}
function wideScreen() {
  return window.matchMedia?.(historyMedia).matches ?? false;
}
function narrowServerScreen() {
  return false;
}

const catalogSuggestions = [
  'Find tenders relevant to my business.',
  'Compare selected tenders.',
  'Explain eligibility requirements.',
  'Find tenders with EMD exemptions.',
  'What documents do I need to apply?',
  'Show upcoming tender deadlines.',
];

const suggested = [
  'Am I eligible for this tender?',
  'What documents are required?',
  'What are the important deadlines?',
  'Explain the technical requirements.',
  'Can a first-time bidder apply?',
  'How much money is required?',
];

function citationHref(tender: string, citation: Answer['citations'][number]) {
  const id = tender || citation.tender_id;
  if (!id) return undefined;
  return (
    (tender ? '/development/tenders/' : '/tenders/') +
    id +
    '/documents/' +
    citation.document_id +
    '/' +
    citation.version_id +
    '?page=' +
    citation.page_start
  );
}

type Citation = Answer['citations'][number];
type OpenSource = (source: Citation, sources: Citation[]) => void;

function CitationLink({
  href,
  source,
  sources,
  open,
  children,
}: {
  href: string;
  source: Citation;
  sources: Citation[];
  open?: OpenSource;
  children: string;
}) {
  return (
    <Link
      className="text-primary underline"
      href={href}
      prefetch={false}
      onNavigate={(event) => {
        if (open && source.tender_id) {
          event.preventDefault();
          open(source, sources);
        }
      }}
    >
      {children}
    </Link>
  );
}

function EvidencePanel({
  sources,
  tender,
  close,
  open,
}: {
  open?: OpenSource;
  sources: Answer['citations'];
  tender: string;
  close: () => void;
}) {
  return (
    <aside className="assistant-evidence" aria-label="Supporting evidence">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">Supporting evidence</h3>
        <button
          type="button"
          className="assistant-icon-button"
          aria-label="Hide evidence"
          onClick={close}
        >
          <X size={17} aria-hidden="true" />
        </button>
      </div>
      {!sources.length && (
        <p className="workspace-empty">Sources from your latest answer will appear here.</p>
      )}
      <ul className="assistant-citations">
        {sources.map((citation) => {
          const href = citationHref(tender, citation);
          return (
            <li key={citation.id} className="assistant-source">
              <p className="font-medium">{citation.tender_reference ?? citation.tender_title}</p>
              {href ? (
                <CitationLink href={href} source={citation} sources={sources} open={open}>
                  {citation.document_name}
                </CitationLink>
              ) : (
                <p>{citation.document_name}</p>
              )}
              <p className="mt-1 text-muted-foreground">
                Page {citation.page_start}
                {citation.version_number ? ' · Version ' + citation.version_number : ''}
              </p>
              {citation.passage && (
                <details>
                  <summary>Read excerpt</summary>
                  <blockquote>{citation.passage}</blockquote>
                </details>
              )}
            </li>
          );
        })}
      </ul>
    </aside>
  );
}

export function AnswerView({
  answer,
  tender,
  open,
}: {
  answer: Answer;
  tender: string;
  open?: OpenSource;
}) {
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
    <section className="assistant-answer">
      {answer.status !== 'answered' && (
        <p className="assistant-warning">{answer.status.replaceAll('_', ' ')}</p>
      )}
      <div className="space-y-2 break-words [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:pl-5">
        <Markdown
          skipHtml
          remarkPlugins={[remarkGfm]}
          components={{
            table: ({ children }) => (
              <div
                className="assistant-table glass-table"
                tabIndex={0}
                role="region"
                aria-label="Answer table"
              >
                <table>{children}</table>
              </div>
            ),
          }}
          allowedElements={[
            'p',
            'h1',
            'h2',
            'h3',
            'h4',
            'h5',
            'h6',
            'table',
            'thead',
            'tbody',
            'tr',
            'th',
            'td',
            'del',
            'strong',
            'em',
            'ol',
            'ul',
            'li',
            'code',
            'pre',
            'blockquote',
            'br',
          ]}
          unwrapDisallowed
        >
          {answer.answer}
        </Markdown>
      </div>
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
      {groups.some(([, items]) => items.length > 0) && (
        <details className="answer-details">
          <summary className="py-2 text-primary">Supporting details</summary>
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
        </details>
      )}
      {comparison && (
        <div className="glass-table" tabIndex={0} role="region" aria-label="Evidence comparison">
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
        <ul aria-label="Source citations" className="assistant-citations">
          {answer.citations.map((citation) => (
            <li className="assistant-source" key={citation.id}>
              {(() => {
                const href = citationHref(tender, citation);
                const title = [
                  '[' + citation.id + ']',
                  citation.tender_title,
                  citation.tender_reference,
                  citation.document_name,
                  citation.document_type,
                  'Page ' +
                    citation.page_start +
                    (citation.page_end > citation.page_start ? '–' + citation.page_end : ''),
                  citation.version_number ? 'Version ' + citation.version_number : null,
                  citation.section,
                  citation.outdated ? 'Superseded version' : null,
                ]
                  .filter(Boolean)
                  .join(' · ');
                return href ? (
                  <CitationLink
                    href={href}
                    source={citation}
                    sources={answer.citations}
                    open={open}
                  >
                    {title}
                  </CitationLink>
                ) : (
                  <p>{title}</p>
                );
              })()}
              {citation.passage && (
                <details>
                  <summary>Supporting excerpt</summary>
                  <blockquote>{citation.passage}</blockquote>
                </details>
              )}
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
        <Copy size={16} aria-hidden="true" /> Copy response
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
  variant = 'inline',
  dismiss,
}: {
  tender: string;
  explain?: boolean;
  catalog?: boolean;
  current?: string | null;
  prepare?: boolean;
  variant?: 'inline' | 'page' | 'panel';
  dismiss?: () => void;
}) {
  const account = useContext(WorkspaceUser);
  const base = catalog
    ? '/api/workspace/assistant/'
    : '/development/tenders/' + tender + '/assistant/data/';
  const shared = useAssistantSession();
  const preferred = useRef(catalog ? shared?.active : '');
  const [selection, setSelection] = useState<Scope | null>(
    shared?.source === current ? shared.scope : null,
  );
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
  const [historyOverride, setHistoryOpen] = useState<boolean | null>(null);
  const wide = useSyncExternalStore(subscribeToWideScreen, wideScreen, narrowServerScreen);
  const historyOpen = historyOverride ?? (variant !== 'panel' && wide);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [reading, setReading] = useState<{ source: Citation; sources: Citation[] }>();
  const returnTarget = useRef<HTMLElement | null>(null);
  const open: OpenSource | undefined =
    catalog && variant === 'page'
      ? (source, sources) => {
          returnTarget.current =
            document.activeElement instanceof HTMLElement ? document.activeElement : null;
          setHistoryOpen(false);
          setEvidenceOpen(false);
          setReading({ source, sources: sources.filter((item) => item.tender_id) });
        }
      : undefined;
  const closeReader = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (reading && document.activeElement?.tagName !== 'SELECT')
      closeReader.current?.focus({ preventScroll: true });
  }, [reading]);
  const [historySearch, setHistorySearch] = useState('');
  const [historyOffset, setHistoryOffset] = useState(0);
  const [historyHasMore, setHistoryHasMore] = useState(false);
  const [name, setName] = useState('');
  const transcript = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const nearEnd = useRef(true);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!catalog || !status?.enabled) return;
    let mounted = true;
    void accountRequest<UserAccount>('auth/me', 'GET', undefined, false)
      .then((user) => {
        if (mounted) setName(user.full_name.trim().split(/\s+/)[0]);
      })
      .catch(() => undefined);
    return () => {
      mounted = false;
    };
  }, [catalog, status?.enabled]);

  useEffect(() => {
    const scroller = transcript.current;
    if (!scroller || !nearEnd.current) return;
    const last = scroller.querySelector('.assistant-message:last-child');
    if (last && last.getBoundingClientRect().height > scroller.clientHeight * 0.85) {
      scroller.scrollTop +=
        last.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16;
    } else {
      scroller.scrollTop = scroller.scrollHeight;
    }
  }, [messages, progress, prompt, answer]);

  useEffect(() => {
    if (composer.current) {
      composer.current.style.height = 'auto';
      composer.current.style.height = Math.min(composer.current.scrollHeight, 148) + 'px';
    }
  }, [draft, status]);

  function handle(problem: unknown, opening = false) {
    if (problem instanceof AssistantError && problem.status === 401) setSignIn(true);
    else if (problem instanceof AssistantError && problem.reason === 'disabled') {
      setError(problem.message);
      setOffline(true);
    } else if (problem instanceof AssistantError && problem.status === 404 && opening)
      setOffline(true);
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
        const availability = statusSchema.parse(await result.json());
        if (cancel.signal.aborted) return;
        setStatus(availability);
        if (!availability.enabled) {
          setOffline(true);
          return;
        }
        const records = await assistantRequest(base, 'conversations', { signal: cancel.signal });
        const history = z.array(conversationSchema).parse(await records.json());
        if (cancel.signal.aborted) return;
        setList(history);
        setHistoryHasMore(history.length === 25);
        if (catalog) {
          const remembered = history.find((entry) => entry.id === preferred.current);
          if (remembered) {
            setActive(remembered.id);
            setTitle(remembered.title);
          }
        }
      } catch (problem) {
        if (!cancel.signal.aborted) handle(problem, true);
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
        const records = z.array(messageSchema).parse(await response.json());
        if (!cancel.signal.aborted) setMessages(records);
      } catch (problem) {
        if (!cancel.signal.aborted) handle(problem);
      }
    }
    void read();
    return () => cancel.abort();
  }, [active, base, page]);

  function select(id: string) {
    setReading(undefined);
    setActive(id);
    if (catalog) shared?.setActive(id);
    setError('');
    nearEnd.current = true;
    setPage(0);
    setMessages([]);
    setAnswer(null);
    setPrompt('');
    setTitle(list.find((item) => item.id === id)?.title ?? '');
  }

  async function create(signal?: AbortSignal) {
    const response = await assistantRequest(base, 'conversations', {
      ...jsonRequest('POST', {}),
      signal,
    });
    const entry = conversationSchema.parse(await response.json());
    setList((existing) => [entry, ...existing]);
    select(entry.id);
    setTitle(entry.title);
    return entry.id;
  }

  async function edit(remove: boolean) {
    if (!active || busy) return;
    if (remove && !window.confirm('Delete this conversation?')) return;
    setBusy(true);
    setError('');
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
    } finally {
      setBusy(false);
    }
  }

  async function loadMoreHistory() {
    try {
      const offset = historyOffset + 25;
      const result = await assistantRequest(base, 'conversations?offset=' + offset);
      const entries = z.array(conversationSchema).parse(await result.json());
      setHistoryHasMore(entries.length === 25);
      setHistoryOffset(offset);
      setList((existing) => [
        ...existing,
        ...entries.filter((entry) => !existing.some((item) => item.id === entry.id)),
      ]);
    } catch (problem) {
      handle(problem);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || draft.trim().length < 2 || (catalog && !scopeReady)) return;
    const question = draft.trim();
    setPage(0);
    nearEnd.current = true;
    const cancel = new AbortController();
    controller.current = cancel;
    setBusy(true);
    setError('');
    setAnswer(null);
    setPrompt(question);
    setProgress(false);
    try {
      const id = active || (await create(cancel.signal));
      setPrompt(question);
      const response = await assistantRequest(base, 'conversations/' + id + '/messages', {
        ...jsonRequest('POST', {
          question,
          ...(catalog
            ? {
                scope: {
                  mode: activeScope.mode,
                  tender_ids: activeScope.tender_ids,
                  document_ids: activeScope.document_ids,
                },
              }
            : {}),
        }),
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

  const destination = catalog
    ? '/assistant' + (current ? '?tender=' + current : '')
    : '/development/tenders/' + tender + '/assistant';
  const fullHref = destination;
  const panel = variant === 'panel';
  const citations =
    (answer ?? [...messages].reverse().find((message) => message.answer)?.answer)?.citations ?? [];
  if (signIn && catalog && !panel) return <SignInRedirect next={destination} />;
  const availability = signIn ? (
    <p>
      Sign in to open your private conversations.{' '}
      <Link className="text-primary underline" href={signInPath(destination)}>
        Sign in
      </Link>
    </p>
  ) : offline ? (
    <p role="status">{error || 'The tender assistant is disabled or unavailable here.'}</p>
  ) : !status ? (
    error ? (
      <p role="alert">{error}</p>
    ) : (
      <LoadingState layout="summary" label="Checking assistant availability…" />
    )
  ) : null;

  return (
    <div className={'assistant-workspace assistant-' + variant}>
      <header className="assistant-header">
        <div className="assistant-identity">
          <span className="assistant-emblem">
            <AssistantMark size={30} />
          </span>
          <div>
            <h2>TenderPilot AI</h2>
            {status?.mode === 'mock' && <p>Offline demonstration</p>}
          </div>
        </div>
        <div className="assistant-tools">
          {!availability && (
            <>
              <button
                type="button"
                className="assistant-icon-button"
                title="New conversation"
                aria-label="New conversation"
                disabled={busy}
                onClick={() => {
                  select('');
                  setDraft('');
                  setHistorySearch('');
                  composer.current?.focus();
                }}
              >
                <Plus size={18} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="assistant-icon-button"
                title="Conversation history"
                aria-label="Conversation history"
                aria-expanded={historyOpen}
                disabled={busy}
                onClick={() => {
                  setReading(undefined);
                  if (!wide) setEvidenceOpen(false);
                  setHistoryOpen(!historyOpen);
                }}
              >
                <History size={18} aria-hidden="true" />
              </button>
            </>
          )}
          {!availability && variant === 'page' && (
            <button
              type="button"
              className="assistant-icon-button"
              title="Supporting evidence"
              aria-label="Supporting evidence"
              aria-expanded={evidenceOpen}
              onClick={() => {
                setReading(undefined);
                if (!wide) setHistoryOpen(false);
                setEvidenceOpen(!evidenceOpen);
              }}
            >
              <Files size={18} aria-hidden="true" />
            </button>
          )}
          {panel && (
            <>
              <Link
                className="assistant-icon-button"
                href={fullHref}
                title="Full screen"
                aria-label="Full screen"
                aria-disabled={busy}
                onClick={(event) => {
                  if (busy) event.preventDefault();
                  else dismiss?.();
                }}
              >
                <Maximize2 size={17} aria-hidden="true" />
              </Link>
              <button
                type="button"
                className="assistant-icon-button"
                onClick={dismiss}
                title="Minimize"
                aria-label="Minimize"
              >
                <Minimize2 size={19} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="assistant-icon-button"
                onClick={() => {
                  controller.current?.abort();
                  dismiss?.();
                }}
                title="Close tender assistant"
                aria-label="Close tender assistant"
              >
                <X size={19} aria-hidden="true" />
              </button>
            </>
          )}
        </div>
      </header>
      {availability ? (
        <div className="assistant-availability">{availability}</div>
      ) : (
        <div
          className={
            'assistant-body' +
            (reading && wide ? ' grid-cols-2!' : '') +
            (historyOpen ? ' assistant-history-visible' : '') +
            (evidenceOpen ? ' assistant-evidence-visible' : '')
          }
        >
          {historyOpen && (
            <aside className="assistant-history" aria-label="Conversation history">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-semibold">Conversations</h3>
                <button
                  type="button"
                  className="assistant-icon-button"
                  title="Hide history"
                  aria-label="Hide history"
                  onClick={() => setHistoryOpen(false)}
                >
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
              <input
                className="control w-full"
                type="search"
                aria-label="Search conversations"
                placeholder="Search conversations"
                value={historySearch}
                onChange={(event) => setHistorySearch(event.target.value)}
              />
              <ul className="assistant-history-list">
                {list
                  .filter((entry) =>
                    entry.title.toLowerCase().includes(historySearch.trim().toLowerCase()),
                  )
                  .map((entry) => (
                    <li key={entry.id}>
                      <button
                        type="button"
                        disabled={busy}
                        aria-current={entry.id === active ? 'true' : undefined}
                        onClick={() => {
                          select(entry.id);
                          if (panel || window.innerWidth < 900) setHistoryOpen(false);
                        }}
                      >
                        <MessageCircle
                          size={16}
                          strokeWidth={1.8}
                          aria-hidden
                          className="action-glyph"
                        />
                        {entry.title}
                      </button>
                    </li>
                  ))}
              </ul>
              {!list.length && (
                <p className="text-sm text-muted-foreground">
                  Your conversations will appear here.
                </p>
              )}
              {historyHasMore && (
                <button
                  type="button"
                  className="control w-full"
                  onClick={() => void loadMoreHistory()}
                >
                  <History size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Load older conversations
                </button>
              )}
              {active && (
                <div className="assistant-history-edit">
                  <label className="block text-sm font-medium">
                    Conversation title
                    <input
                      className="control mt-1 w-full"
                      maxLength={100}
                      value={title}
                      onChange={(event) => setTitle(event.target.value)}
                    />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="control"
                      disabled={busy || !title.trim()}
                      onClick={() => void edit(false)}
                    >
                      <Pencil size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      Rename
                    </button>
                    <button
                      type="button"
                      className="control text-destructive"
                      disabled={busy}
                      onClick={() => void edit(true)}
                    >
                      <Trash2 size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      Delete
                    </button>
                  </div>
                </div>
              )}
            </aside>
          )}
          {reading && (
            <aside
              aria-label="Source reader"
              className="min-w-0 overflow-y-auto overscroll-contain border-r border-border bg-card/60 p-3 text-sm"
            >
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">Evidence reader</h3>
                <button
                  type="button"
                  className="control"
                  ref={closeReader}
                  onClick={() => {
                    setReading(undefined);
                    requestAnimationFrame(() => {
                      (returnTarget.current?.isConnected
                        ? returnTarget.current
                        : composer.current
                      )?.focus();
                    });
                  }}
                >
                  <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                  Back to answer
                </button>
              </div>
              <label className="block">
                Cited document and version
                <select
                  className="control my-2 w-full"
                  value={reading.sources.indexOf(reading.source)}
                  onChange={(event) =>
                    setReading({ ...reading, source: reading.sources[Number(event.target.value)] })
                  }
                >
                  {reading.sources.map((source, index) => (
                    <option key={source.id} value={index}>
                      [{source.id}] {source.document_name} ·{' '}
                      {source.version_number
                        ? 'v' + source.version_number
                        : source.version_id.slice(0, 8)}{' '}
                      · p. {source.page_start}
                    </option>
                  ))}
                </select>
              </label>
              {reading.source.outdated && (
                <p className="mb-2 text-warning">Superseded version · verify the latest notice.</p>
              )}
              <PublishedPage
                key={reading.source.version_id + reading.source.id + reading.source.page_start}
                path={[
                  'assistant/sources',
                  reading.source.tender_id,
                  reading.source.document_id,
                  reading.source.version_id,
                ].join('/')}
                page={reading.source.page_start}
                passage={reading.source.passage}
              />
              <Link
                href={citationHref('', reading.source)!}
                className="mt-2 block py-2 text-primary underline"
              >
                Open separate reader
              </Link>
              <nav aria-label="Bid decisions" className="flex flex-wrap gap-4">
                {['eligibility', 'preparation', '#corrigenda'].map((segment, i) => (
                  <Link
                    key={segment}
                    className="py-2 text-primary underline"
                    href={'/tenders/' + reading.source.tender_id + (i === 2 ? '' : '/') + segment}
                  >
                    {['Eligibility', 'Checklist & finance', 'Amendments'][i]}
                  </Link>
                ))}
              </nav>
            </aside>
          )}
          <section
            className={'assistant-conversation' + (reading && !wide ? ' hidden!' : '')}
            aria-label="Conversation"
          >
            <div
              className="assistant-transcript"
              ref={transcript}
              onScroll={(event) => {
                const element = event.currentTarget;
                nearEnd.current =
                  element.scrollHeight - element.scrollTop - element.clientHeight < 100;
              }}
            >
              <div className="assistant-thread">
                <p role="status" className="assistant-index-status">
                  {status?.documents_ready
                    ? 'Current documents indexed'
                    : 'Documents are not ready for search'}
                </p>
                {!status?.documents_ready && (
                  <p className="mb-3 text-sm text-muted-foreground">
                    Evidence-backed answers need an authorized document that has finished indexing.
                  </p>
                )}
                {active && (page > 0 || messages.length === 40) && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy || page === 0}
                      className="control"
                      onClick={() => {
                        setReading(undefined);
                        setPage(page - 1);
                      }}
                    >
                      <ArrowRight
                        size={16}
                        strokeWidth={1.8}
                        aria-hidden
                        className="action-glyph"
                      />
                      Newer messages
                    </button>
                    <button
                      type="button"
                      disabled={busy || messages.length < 40}
                      className="control"
                      onClick={() => {
                        nearEnd.current = false;
                        setReading(undefined);
                        setPage(page + 1);
                      }}
                    >
                      <ArrowLeft size={16} strokeWidth={1.8} aria-hidden className="action-glyph" />
                      Older messages
                    </button>
                  </div>
                )}
                {!messages.length && !prompt && (
                  <div className="assistant-welcome">
                    <span className="assistant-emblem">
                      <AssistantMark size={40} />
                    </span>
                    {name && <p className="assistant-greeting">Hello, {name}.</p>}
                    <h3>
                      {catalog && activeScope.mode !== 'current'
                        ? 'Explore opportunities'
                        : 'Ask about this tender'}
                    </h3>
                    <p>Verify AI answers against the source. Eligibility is never guaranteed.</p>
                    <div className="assistant-suggestions">
                      {(catalog && activeScope.mode !== 'current'
                        ? catalogSuggestions
                        : suggested
                      ).map((item) => (
                        <button
                          type="button"
                          key={item}
                          onClick={() => {
                            setDraft(item);
                            composer.current?.focus();
                          }}
                        >
                          {item}
                          <ArrowUp size={15} aria-hidden="true" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <div aria-live="polite" className="space-y-5">
                  {messages.map((message) => (
                    <article className="assistant-message" key={message.id}>
                      <div className="assistant-user-row">
                        <p className="assistant-user-message">{message.question}</p>
                        {account && <UserAvatar userId={account.id} name={account.full_name} />}
                      </div>
                      {message.answer ? (
                        <AnswerView open={open} answer={message.answer} tender={tender} />
                      ) : (
                        <p className="text-sm text-muted-foreground">Request {message.status}</p>
                      )}
                    </article>
                  ))}
                  {prompt && (
                    <article className="assistant-message">
                      <div className="assistant-user-row">
                        <p className="assistant-user-message">{prompt}</p>
                        {account && <UserAvatar userId={account.id} name={account.full_name} />}
                      </div>
                      {answer ? (
                        <AnswerView open={open} answer={answer} tender={tender} />
                      ) : (
                        busy && (
                          <p className="assistant-progress" role="status">
                            {progress ? 'Reviewing tender evidence…' : 'Starting request…'}
                          </p>
                        )
                      )}
                    </article>
                  )}
                </div>
              </div>
            </div>
            <div className="assistant-dock">
              {error && (
                <p className="assistant-warning mb-2" role="alert">
                  {error}
                </p>
              )}
              {catalog && (
                <ScopePicker
                  current={current}
                  scope={activeScope}
                  onChange={(value) => {
                    setSelection(value);
                    shared?.setScope(value, current);
                  }}
                />
              )}
              <form className="assistant-composer" onSubmit={(event) => void submit(event)}>
                <label htmlFor={'assistant-input-' + variant} className="sr-only">
                  {catalog ? 'Ask about the selected scope' : 'Ask about this tender'}
                </label>
                <textarea
                  ref={composer}
                  id={'assistant-input-' + variant}
                  value={draft}
                  maxLength={800}
                  placeholder="Ask anything about government tenders..."
                  required
                  rows={1}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (
                      event.key === 'Enter' &&
                      !event.shiftKey &&
                      !event.nativeEvent.isComposing
                    ) {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }}
                />
                {busy ? (
                  <button
                    type="button"
                    className="assistant-send"
                    onClick={() => controller.current?.abort()}
                    title="Stop generation"
                    aria-label="Stop generation"
                  >
                    <Square size={16} aria-hidden="true" />
                  </button>
                ) : (
                  <button
                    className="assistant-send"
                    disabled={draft.trim().length < 2 || (catalog && !scopeReady)}
                    title={
                      error && draft === prompt ? 'Retry question (Enter)' : 'Send question (Enter)'
                    }
                    aria-label={error && draft === prompt ? 'Retry question' : 'Send question'}
                  >
                    {error && draft === prompt ? (
                      <RefreshCw size={18} aria-hidden="true" />
                    ) : (
                      <ArrowUp size={20} aria-hidden="true" />
                    )}
                  </button>
                )}
              </form>
            </div>
          </section>
          {evidenceOpen && variant === 'page' && (
            <EvidencePanel
              sources={citations}
              open={open}
              tender={tender}
              close={() => setEvidenceOpen(false)}
            />
          )}
        </div>
      )}
    </div>
  );
}

function SignInRedirect({ next }: { next: string }) {
  const target = signInPath(next);
  useEffect(() => {
    window.location.replace(target);
  }, [target]);
  return (
    <p className="glass p-5">
      Your session ended. <Link href={target}>Sign in to continue</Link>
    </p>
  );
}
