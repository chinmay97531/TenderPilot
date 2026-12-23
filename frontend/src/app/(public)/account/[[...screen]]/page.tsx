import { notFound, redirect } from 'next/navigation';
import { PulseProvider } from '@/features/account/workspace-home';
import { readPulse } from '@/features/tenders/pulse';
import { AccountPages } from '@/features/account/account-pages';
import { authPaths, safeReturn } from '@/features/account/routes';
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
      'continue',
      'recommendations',
      'deadlines',
      'saved-tenders',
      'eligibility',
      'bid-preparation',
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
  if (!demo && Object.hasOwn(authPaths, screen)) {
    const destination = new URLSearchParams();
    if (query.next) {
      const candidate =
        typeof query.next === 'string' &&
        query.google === 'failed' &&
        query.next.startsWith('/account/continue?next=')
          ? (new URLSearchParams(query.next.split('?')[1]).get('next') ?? undefined)
          : query.next;
      destination.set('next', safeReturn(candidate));
    }
    if (query.google === 'failed') destination.set('google', 'failed');
    redirect(
      authPaths[screen as keyof typeof authPaths] + (destination.size ? '?' + destination : ''),
    );
  }
  return (
    <main id="main-content" className="shell py-8">
      <PulseProvider value={!demo && screen === 'dashboard' ? readPulse() : null}>
        <AccountPages
          key={screen}
          screen={screen}
          demo={demo}
          next={safeReturn(query.next)}
          googleFailed={query.google === 'failed'}
          googleAvatar={typeof query.avatar === 'string' ? query.avatar : undefined}
        />
      </PulseProvider>
    </main>
  );
}
