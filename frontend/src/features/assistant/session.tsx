'use client';

import { createContext, type ReactNode, useContext, useState } from 'react';
import type { Scope } from './scope-picker';

type AssistantSession = {
  active: string;
  scope: Scope | null;
  source: string | null;
  setActive: (id: string) => void;
  setScope: (scope: Scope, source: string | null) => void;
};

const Session = createContext<AssistantSession | null>(null);

export function AssistantSessionProvider({ children }: { children: ReactNode }) {
  const [active, setActive] = useState('');
  const [selection, setSelection] = useState<{ scope: Scope | null; source: string | null }>({
    scope: null,
    source: null,
  });
  return (
    <Session.Provider
      value={{
        ...selection,
        active,
        setActive,
        setScope: (scope, source) => setSelection({ scope, source }),
      }}
    >
      {children}
    </Session.Provider>
  );
}

export function useAssistantSession() {
  return useContext(Session);
}
