'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState, useEffect } from 'react';
import { accountRequest, AccountError } from './client';
import { onboardingPath, signInPath } from './routes';
import type { ProfileView } from './types';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';

export function ContinueSession({ next }: { next: string }) {
  const router = useRouter();
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    void accountRequest<ProfileView>('business-profile')
      .then(({ data }) => {
        if (active)
          router.replace(
            data.completed || next === '/account/onboarding' ? next : onboardingPath(next),
          );
      })
      .catch((problem: unknown) => {
        if (!active) return;
        if (problem instanceof AccountError && problem.status === 401)
          router.replace(signInPath(next));
        else setError('Could not load your business profile. Reload to try again.');
      });
    return () => {
      active = false;
    };
  }, [next, router]);
  if (error)
    return (
      <div className="glass space-y-4 p-5">
        <ErrorState message={error} />
        <Link className="text-primary underline" href={signInPath(next)}>
          Return to sign in
        </Link>
      </div>
    );
  return <LoadingState label="Opening your workspace…" />;
}
