import { Landmark } from 'lucide-react';
import { ThemeToggle } from '@/components/layout/theme-toggle';

export function SiteHeader() {
  return (
    <header className="border-b border-border">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4 sm:px-10">
        <p className="flex items-center gap-3 font-semibold">
          <span className="grid size-9 place-items-center rounded-lg bg-primary text-primary-foreground">
            <Landmark aria-hidden="true" className="size-5" />
          </span>
          TenderPilot
        </p>
        <ThemeToggle />
      </div>
    </header>
  );
}
