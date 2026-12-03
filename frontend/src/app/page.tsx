import Link from 'next/link';
import { ClipboardList, FileText, Search } from 'lucide-react';
import { BackendStatus } from '@/features/status/backend-status';

const steps = [
  {
    icon: Search,
    heading: 'Find relevant notices',
    body: 'Search by keyword, bid reference, or submission deadline.',
  },
  {
    icon: FileText,
    heading: 'Review the official documents',
    body: 'Check the published notice, bid documents, and amendments before deciding to apply.',
  },
  {
    icon: ClipboardList,
    heading: 'Plan your response',
    body: 'Identify the documents, deadlines, and eligibility conditions you need to verify.',
  },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-6xl px-6 py-12 sm:px-10 sm:py-16">
      <section className="grid items-center gap-8 border-b border-border pb-12 md:grid-cols-[1.6fr_1fr]">
        <div>
          <h1 className="max-w-xl text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
            Find government tenders for your business
          </h1>
          <p className="mt-4 max-w-xl text-lg leading-relaxed text-muted-foreground">
            Explore Indian procurement notices and review official bid documents. TenderPilot is
            free for businesses and first-time applicants.
          </p>
          <Link
            href="/tenders"
            className="mt-6 inline-flex min-h-11 items-center rounded-lg bg-primary px-5 font-semibold text-primary-foreground hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring"
          >
            Explore tenders
          </Link>
        </div>
        <BackendStatus />
      </section>
      <section aria-labelledby="how-it-works" className="py-9">
        <h2 id="how-it-works" className="text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="mt-5 grid gap-7 md:grid-cols-3">
          {steps.map(({ icon: Icon, heading, body }) => (
            <li key={heading}>
              <Icon aria-hidden="true" className="mb-3 size-6 text-success" />
              <h3 className="font-semibold">{heading}</h3>
              <p className="mt-1 leading-relaxed text-muted-foreground">{body}</p>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
