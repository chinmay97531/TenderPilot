import { Waves } from '@/features/terminal/motion';
import Link from 'next/link';
import { BrandLogo } from '@/components/ui/brand-logo';
import { ThemeToggle } from '@/components/layout/theme-toggle';
import type { ReactNode } from 'react';

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <main id="main-content" className="auth-shell mesh">
      <Waves />
      <div className="flex w-full max-w-[29rem] flex-wrap items-center justify-between gap-2">
        <Link href="/" className="text-lg">
          <BrandLogo />
        </Link>
        <ThemeToggle />
      </div>
      {children}
      <Link href="/tenders" className="text-sm text-primary hover:underline">
        Explore tenders
      </Link>
    </main>
  );
}
