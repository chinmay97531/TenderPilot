import type { ReactNode } from 'react';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import { FloatingAssistant } from '@/features/assistant/floating';
import { SiteHeader } from '@/components/layout/site-header';
import { demoAccess, demoDisabled } from '@/lib/development-auth';

export default async function PublicLayout({ children }: { children: ReactNode }) {
  const demo = !demoDisabled();
  if (demo && !demoAccess(await headers())) notFound();
  return (
    <>
      <SiteHeader demo={demo} />
      {children}
      {!demo && <FloatingAssistant />}
    </>
  );
}
