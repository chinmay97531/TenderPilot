import { BrandLogo } from '@/components/ui/brand-logo';
import Link from 'next/link';

export default function DevelopmentTenderNotFound() {
  return (
    <main className="shell py-10" id="main-content">
      <BrandLogo size={34} />
      <h1 className="text-xl font-semibold">Tender not found</h1>
      <Link href="/development/tenders" className="text-primary hover:underline">
        Return to the development catalog
      </Link>
    </main>
  );
}
