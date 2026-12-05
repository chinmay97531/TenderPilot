'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useId, useRef, useState } from 'react';
import { MessageCircle, X } from 'lucide-react';
import { TenderChat } from './chat';

export function FloatingAssistant() {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const id = useId();
  const path = usePathname();
  const current = /^\/tenders\/([a-f0-9-]{36})(?:\/|$)/i.exec(path)?.[1] ?? null;
  const [started, setStarted] = useState(false);
  if (path.startsWith('/development') || path === '/assistant') return null;

  return (
    <>
      <button
        ref={opener}
        type="button"
        className="fixed right-4 bottom-4 z-30 grid size-12 place-items-center rounded-full bg-primary text-primary-foreground shadow-lg"
        aria-label="Open tender assistant"
        aria-haspopup="dialog"
        onClick={() => {
          setStarted(true);
          dialog.current?.showModal();
        }}
      >
        <MessageCircle size={22} aria-hidden="true" />
      </button>
      <dialog
        ref={dialog}
        aria-labelledby={id}
        className="glass-elevated fixed inset-auto right-0 bottom-0 m-0 max-h-[92dvh] w-full max-w-none overflow-y-auto rounded-b-none p-4 text-foreground sm:right-5 sm:bottom-5 sm:max-w-4xl sm:rounded-2xl"
        onClose={() => opener.current?.focus()}
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-semibold" id={id}>
            Tender assistant
          </h2>
          <div className="flex items-center gap-2">
            <Link
              className="control"
              href={current ? '/assistant?tender=' + current : '/assistant'}
              onClick={() => dialog.current?.close()}
            >
              Full screen
            </Link>
            <button
              type="button"
              aria-label="Close tender assistant"
              className="control"
              onClick={() => dialog.current?.close()}
            >
              <X aria-hidden="true" />
            </button>
          </div>
        </div>
        {started && <TenderChat tender="" catalog current={current} />}
      </dialog>
    </>
  );
}
