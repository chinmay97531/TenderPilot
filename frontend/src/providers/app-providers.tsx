'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from 'next-themes';
import { type ReactNode, useEffect, useState } from 'react';

export function AppProviders({ children }: { children: ReactNode }) {
  useEffect(() => {
    try {
      if (localStorage.getItem('motion') === 'reduce')
        document.documentElement.dataset.motion = 'reduce';
    } catch {
      /* Storage disabled. */
    }
  }, []);
  const [queryClient] = useState(() => new QueryClient());

  return (
    <ThemeProvider attribute="class" defaultTheme="dark" enableSystem disableTransitionOnChange>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </ThemeProvider>
  );
}
