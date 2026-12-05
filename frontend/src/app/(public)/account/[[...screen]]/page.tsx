import { notFound } from 'next/navigation';
import { AccountPages } from '@/features/account/account-pages';
import { safeReturn } from '@/features/account/client';
import { demoDisabled } from '@/lib/development-auth';

export default async function AccountPage({
  params,
  searchParams,
}: PageProps<'/account/[[...screen]]'>) {
  const query = await searchParams;
  const parts = (await params).screen ?? [];
  const screen = parts[0] ?? 'dashboard';
  const demo = !demoDisabled();
  if (demo && !['dashboard', 'login', 'searches', 'notifications', 'onboarding'].includes(screen))
    notFound();
  if (
    parts.length > 1 ||
    ![
      'dashboard',
      'notifications',
      'searches',
      'login',
      'register',
      'onboarding',
      'settings',
      'verify',
      'forgot',
      'reset',
    ].includes(screen)
  )
    notFound();
  return (
    <main id="main-content" className="shell py-8">
      <AccountPages
        key={screen}
        screen={screen}
        demo={demo}
        next={safeReturn(query.next)}
        googleFailed={query.google === 'failed'}
      />
    </main>
  );
}
