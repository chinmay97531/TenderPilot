import { BrandLogo } from '@/components/ui/brand-logo';
import Link from 'next/link';
import { buttonClass } from '@/components/ui/button';

export default function TenderNotFound() {
  return (
    <main id="main-content" className="shell py-10">
      <section className="glass max-w-xl space-y-3 p-6">
        <BrandLogo size={34} />
        <h1 className="text-xl font-semibold">Tender not found</h1>
        <p className="text-muted-foreground">This tender is unavailable in the public catalog.</p>
        <Link href="/tenders" className={buttonClass('primary')}>
          Explore tenders
        </Link>
      </section>
    </main>
  );
}
