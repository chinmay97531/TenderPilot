import { z } from 'zod';
import { TenderChat } from '@/features/assistant/chat';

export default async function AssistantPage({ searchParams }: PageProps<'/assistant'>) {
  const selected = z.uuid().safeParse((await searchParams).tender);
  return (
    <main className="assistant-page-frame" id="main-content">
      <h1 className="sr-only">Tender assistant</h1>
      <TenderChat
        tender=""
        catalog
        current={selected.success ? selected.data : null}
        variant="page"
      />
    </main>
  );
}
