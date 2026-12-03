'use client';

import { Monitor, Moon, Sun } from 'lucide-react';
import { useTheme } from 'next-themes';
import { useSyncExternalStore } from 'react';

const choices = [
  { key: 'light', title: 'Light', Icon: Sun },
  { key: 'dark', title: 'Dark', Icon: Moon },
  { key: 'system', title: 'System', Icon: Monitor },
];
const subscribe = () => () => {};

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );

  return (
    <div
      aria-label="Color theme"
      role="group"
      className="inline-flex rounded-xl border border-border bg-card p-0.5"
    >
      {choices.map(({ key, title, Icon }) => (
        <button
          key={key}
          type="button"
          aria-label={title + ' theme'}
          aria-pressed={mounted && theme === key}
          title={title}
          onClick={() => setTheme(key)}
          className="grid size-11 place-items-center rounded-lg text-muted-foreground hover:bg-muted aria-pressed:bg-muted aria-pressed:text-primary"
        >
          <Icon size={16} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
