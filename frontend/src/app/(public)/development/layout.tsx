import type { Metadata } from 'next';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { demoAccess, protectedCatalogAccess } from '@/lib/development-auth';

export const metadata: Metadata = {
  title: 'Protected catalog | TenderPilot',
  robots: { index: false, follow: false },
};

export default async function DevelopmentLayout({ children }: { children: ReactNode }) {
  const incoming = await headers();
  if (protectedCatalogAccess(incoming) !== 200) notFound();
  const demo = demoAccess(incoming);
  return (
    <>
      <div className="shell pt-5">
        <div className="glass flex flex-wrap items-center gap-x-5 gap-y-2 p-4">
          <p className="font-semibold">
            {demo ? 'Synthetic judge demo' : 'Private development data'}
          </p>
          <nav
            aria-label={demo ? 'Demo' : 'Development'}
            className="flex flex-wrap gap-4 text-sm text-primary"
          >
            <Link prefetch={false} href="/development">
              Overview
            </Link>
            <Link prefetch={false} href="/development/tenders">
              Tender catalog
            </Link>
            {!demo && (
              <Link prefetch={false} href="/development/ingestion">
                Ingestion history
              </Link>
            )}
          </nav>
        </div>
      </div>
      {children}
    </>
  );
}
