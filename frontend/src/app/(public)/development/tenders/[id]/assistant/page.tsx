import Link from 'next/link';
import { notFound } from 'next/navigation';
import { z } from 'zod';
import { TenderChat } from '@/features/assistant/chat';
import { readDevelopmentTender } from '@/features/tenders/catalog-api';

export default async function AssistantPage({
  params,
  searchParams,
}: PageProps<'/development/tenders/[id]/assistant'>) {
  const id = z.uuid().safeParse((await params).id);
  if (!id.success) notFound();
  const tender = await readDevelopmentTender(id.data);
  const base = '/development/tenders/' + id.data;
  return (
    <main id="main-content" className="shell space-y-5 py-8">
      <nav className="flex gap-4">
        <Link className="text-primary" href={base}>
          Back to tender
        </Link>
        <Link className="text-primary" href={base + '/documents'}>
          Local documents
        </Link>
      </nav>
      <h1 className="text-3xl font-semibold">Tender assistant</h1>
      <p className="text-muted-foreground">{tender.title}</p>
      <TenderChat
        tender={id.data}
        explain={(await searchParams).explain === '1'}
        prepare={(await searchParams).prepare === '1'}
      />
    </main>
  );
}
