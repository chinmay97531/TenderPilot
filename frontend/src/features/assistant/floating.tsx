'use client';

import { LoadingState } from '@/components/ui/loading-state';
import { usePathname } from 'next/navigation';
import { useId, useRef, useState } from 'react';
import { AssistantMark } from '@/components/ui/brand-logo';
import dynamic from 'next/dynamic';

const TenderChat = dynamic(() => import('./chat').then((module) => module.TenderChat), {
  loading: () => <LoadingState layout="summary" label="Opening assistant…" />,
});

export function FloatingAssistant() {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const id = useId();
  const path = usePathname();
  const current = /^\/tenders\/([a-f0-9-]{36})(?:\/|$)/i.exec(path)?.[1] ?? null;
  const [started, setStarted] = useState(false);
  const [open, setOpen] = useState(false);
  if (path.startsWith('/development') || path === '/assistant' || path === '/account/continue')
    return null;

  return (
    <>
      <button
        ref={opener}
        type="button"
        className="assistant-launcher"
        aria-label="Open tender assistant"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={id}
        title="Ask TenderPilot"
        onClick={() => {
          setStarted(true);
          setOpen(true);
          dialog.current?.showModal();
        }}
      >
        <AssistantMark size={30} />
        <span>Ask TenderPilot</span>
      </button>
      <dialog
        id={id}
        ref={dialog}
        aria-label="TenderPilot AI assistant"
        className="assistant-dialog"
        onClose={() => {
          setOpen(false);
          opener.current?.focus();
        }}
        onCancel={(event) => {
          event.preventDefault();
          dialog.current?.close();
        }}
      >
        {started && (
          <TenderChat
            tender=""
            catalog
            current={current}
            variant="panel"
            dismiss={() => dialog.current?.close()}
          />
        )}
      </dialog>
    </>
  );
}
