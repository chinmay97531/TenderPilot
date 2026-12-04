import type { Metadata } from 'next';
import { headers } from 'next/headers';
import { notFound } from 'next/navigation';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { checkDevelopmentAccess, localCatalogToken } from '@/lib/development-auth';

export const metadata: Metadata = {
  title: 'Local development | TenderPilot',
  robots: { index: false, follow: false },
};

export default async function DevelopmentLayout({ children }: { children: ReactNode }) {
  if (checkDevelopmentAccess(await headers(), localCatalogToken()) !== 200) notFound();
  return (
    <>
      <div className="shell pt-5">
        <div className="glass flex flex-wrap items-center gap-x-5 gap-y-2 p-4">
          <p className="font-semibold">Private development data</p>
          <nav aria-label="Development" className="flex flex-wrap gap-4 text-sm text-primary">
            <Link prefetch={false} href="/development">
              Overview
            </Link>
            <Link prefetch={false} href="/development/tenders">
              Tender catalog
            </Link>
            <Link prefetch={false} href="/development/ingestion">
              Ingestion history
            </Link>
          </nav>
        </div>
      </div>
      {children}
    </>
  );
}
