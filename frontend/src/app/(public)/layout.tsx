import type { ReactNode } from 'react';
import { cookies, headers } from 'next/headers';
import { notFound } from 'next/navigation';
import { TenderSession } from '@/features/account/tender-session';
import { AssistantSessionProvider } from '@/features/assistant/session';
import { FloatingAssistant } from '@/features/assistant/floating';
import { WorkspaceChrome } from '@/components/layout/workspace-chrome';
import { SiteHeader } from '@/components/layout/site-header';
import { demoAccess, demoDisabled } from '@/lib/development-auth';

export default async function PublicLayout({ children }: { children: ReactNode }) {
  const demo = !demoDisabled();
  if (demo && !demoAccess(await headers())) notFound();
  if (demo) {
    return (
      <>
        <SiteHeader demo />
        {children}
      </>
    );
  }
  const jar = await cookies();
  return (
    <AssistantSessionProvider>
      <WorkspaceChrome
        publicHeader={<SiteHeader />}
        mayHaveSession={jar.has('tp_access') || jar.has('tp_refresh')}
      >
        <TenderSession>{children}</TenderSession>
      </WorkspaceChrome>
      <FloatingAssistant />
    </AssistantSessionProvider>
  );
}
