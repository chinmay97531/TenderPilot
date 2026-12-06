'use client';

import { usePathname, useRouter } from 'next/navigation';
import { type ReactNode, useEffect, useState } from 'react';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { AccountError, accountRequest } from './client';
import { protectedPath, signInPath } from './routes';

function VerifyTenderSession({ path, children }: { path: string; children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const router = useRouter();
  useEffect(() => {
    let active = true;
    void accountRequest('auth/me')
      .then(() => {
        if (active) setReady(true);
      })
      .catch((problem: unknown) => {
        if (!active) return;
        if (problem instanceof AccountError && problem.status === 401)
          router.replace(signInPath(path + window.location.search));
        else setError('Unable to verify your session. Reload to try again.');
      });
    return () => {
      active = false;
    };
  }, [path, router]);
  return ready ? (
    children
  ) : (
    <main id="main-content" className="shell py-8">
      {error ? <ErrorState message={error} /> : <LoadingState label="Checking your session…" />}
    </main>
  );
}

export function TenderSession({ children }: { children: ReactNode }) {
  const path = usePathname();
  if (!path.startsWith('/tenders/') || !protectedPath(path)) return children;
  return (
    <VerifyTenderSession key={path} path={path}>
      {children}
    </VerifyTenderSession>
  );
}
