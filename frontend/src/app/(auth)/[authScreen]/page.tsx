import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { AccountPages } from '@/features/account/account-pages';
import { AuthShell } from '@/features/account/auth-shell';
import { authPaths, safeReturn } from '@/features/account/routes';
import { demoDisabled } from '@/lib/development-auth';

export const metadata: Metadata = { title: 'Your account | TenderPilot', robots: 'noindex' };

export default async function Authentication({ params, searchParams }: PageProps<'/[authScreen]'>) {
  const [{ authScreen }, query] = await Promise.all([params, searchParams]);
  const match = Object.entries(authPaths).find(([, path]) => path === '/' + authScreen);
  if (!match || !demoDisabled()) notFound();

  return (
    <AuthShell>
      <AccountPages
        screen={match[0]}
        next={safeReturn(query.next)}
        googleFailed={query.google === 'failed'}
      />
    </AuthShell>
  );
}
