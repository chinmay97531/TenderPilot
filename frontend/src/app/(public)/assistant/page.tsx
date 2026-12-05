import { z } from 'zod';
import { TenderChat } from '@/features/assistant/chat';

export default async function AssistantPage({ searchParams }: PageProps<'/assistant'>) {
  const selected = z.uuid().safeParse((await searchParams).tender);
  return (
    <main className="shell space-y-5 py-8" id="main-content">
      <h1 className="text-3xl font-semibold">Tender assistant</h1>
      <TenderChat tender="" catalog current={selected.success ? selected.data : null} />
    </main>
  );
}
