import { BackendStatus } from '@/features/status/backend-status';

export default function Home() {
  return (
    <main className="mx-auto grid max-w-6xl items-end gap-12 px-6 py-20 sm:px-10 sm:py-28 lg:grid-cols-[1.5fr_1fr]">
      <div>
        <h1 className="font-serif text-6xl leading-none tracking-[-0.06em] sm:text-8xl">
          TenderPilot
        </h1>
        <p className="mt-6 max-w-lg text-lg leading-relaxed text-muted-foreground sm:text-xl">
          A platform for discovering government tenders, understanding eligibility, and preparing
          for public procurement.
        </p>
      </div>
      <BackendStatus />
    </main>
  );
}
