import Link from 'next/link';

export default function DevelopmentTenderNotFound() {
  return (
    <main className="shell py-10" id="main-content">
      <h1 className="text-xl font-semibold">Tender not found</h1>
      <Link href="/development/tenders" className="text-primary hover:underline">
        Return to the development catalog
      </Link>
    </main>
  );
}
