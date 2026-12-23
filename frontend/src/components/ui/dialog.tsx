'use client';

import { X } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { Button } from '@/components/ui/button';

export function Dialog({
  title,
  trigger,
  children,
  shortcut = false,
}: {
  title: string;
  trigger: ReactNode;
  children: ReactNode;
  shortcut?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const id = useId();
  useEffect(() => {
    if (!shortcut) return;
    function open(event: KeyboardEvent) {
      if (
        event.key.toLowerCase() === 'k' &&
        (event.metaKey || event.ctrlKey) &&
        !document.querySelector('dialog[open]')
      ) {
        event.preventDefault();
        dialog.current?.showModal();
      }
    }
    window.addEventListener('keydown', open);
    return () => window.removeEventListener('keydown', open);
  }, [shortcut]);
  return (
    <>
      <Button ref={opener} aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        {trigger}
      </Button>
      <dialog
        ref={dialog}
        aria-labelledby={id}
        className="dialog-panel glass-elevated fixed inset-x-0 top-auto bottom-0 m-0 w-full max-w-none rounded-b-none p-5 text-foreground sm:inset-0 sm:m-auto sm:w-[min(92vw,36rem)] sm:rounded-[var(--surface-radius)]"
        onKeyDown={(event) => {
          if (!shortcut || !['ArrowDown', 'ArrowUp'].includes(event.key)) return;
          const list = Array.from(
            event.currentTarget.querySelectorAll<HTMLElement>('input,nav a,nav button'),
          );
          const index = list.indexOf(event.target as HTMLElement);
          event.preventDefault();
          list[(index + (event.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length]?.focus();
        }}
        onClose={() => {
          dialog.current?.querySelector('form')?.reset();
          opener.current?.focus({ preventScroll: true });
        }}
        onClick={(event) => {
          if (event.target instanceof Element && event.target.closest('[data-dialog-close]')) {
            dialog.current?.close();
          }
        }}
      >
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 id={id} className="text-xl font-semibold">
            {title}
          </h2>
          <Button
            variant="ghost"
            className="w-11 px-0"
            aria-label={'Close ' + title}
            onClick={() => dialog.current?.close()}
          >
            <X size={18} aria-hidden="true" />
          </Button>
        </div>
        {children}
      </dialog>
    </>
  );
}
