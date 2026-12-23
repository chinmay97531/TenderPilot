'use client';

import { Search } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useTransition } from 'react';
import { Button, buttonClass } from '@/components/ui/button';
import { catalogHref, type CatalogView } from './catalog-navigation';

export function CatalogSearch({
  filters,
  view,
  base = '/tenders',
}: {
  filters: string;
  view: CatalogView;
  base?: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const timeout = useRef<ReturnType<typeof setTimeout>>(undefined);
  const requested = useRef<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const search = new URLSearchParams(filters);
  const current = search.get('q') ?? '';

  useEffect(() => () => clearTimeout(timeout.current), []);
  useEffect(() => {
    const committed = catalogHref(new URLSearchParams(filters), view, { page: null }, base);
    if (requested.current === committed) {
      requested.current = null;
    } else if (
      input.current &&
      (requested.current === null || input.current !== document.activeElement)
    ) {
      input.current.value = current;
      requested.current = null;
    }
  }, [filters, current, view, base]);

  function navigate(raw: string, submit = false) {
    const query = raw.trim();
    const destination = catalogHref(search, view, { q: query || null, page: null }, base);
    if (
      (!submit && query === current && requested.current === null) ||
      requested.current === destination
    )
      return;
    requested.current = destination;
    startTransition(() => {
      if (submit) router.push(destination);
      else router.replace(destination, { scroll: false });
    });
  }

  return (
    <form
      action={base}
      method="get"
      className="catalog-search glass flex flex-wrap items-center gap-2 p-2"
      onSubmit={(event) => {
        event.preventDefault();
        clearTimeout(timeout.current);
        navigate(String(new FormData(event.currentTarget).get('q') ?? ''), true);
      }}
    >
      {[...search]
        .filter(([key]) => key !== 'q' && key !== 'page')
        .map(([key, value]) => (
          <input key={key} type="hidden" name={key} value={value} />
        ))}
      {view === 'cards' && <input type="hidden" name="view" value="cards" />}
      <label className="flex min-w-44 flex-1 items-center gap-2 pl-2">
        <Search size={19} className="shrink-0 text-primary" aria-hidden="true" />
        <span className="sr-only">Keyword or tender reference</span>
        <input
          className="min-h-11 min-w-0 flex-1 rounded-md bg-transparent px-1 text-sm placeholder:text-muted-foreground"
          name="q"
          ref={input}
          maxLength={180}
          defaultValue={current}
          placeholder="Keyword or reference"
          onChange={(event) => {
            const value = event.currentTarget.value;
            clearTimeout(timeout.current);
            timeout.current = setTimeout(() => navigate(value), 400);
          }}
        />
      </label>
      {current && (
        <Link
          href={catalogHref(search, view, { q: null, page: null }, base)}
          className={buttonClass('ghost', 'px-2')}
          onClick={() => {
            clearTimeout(timeout.current);
            requested.current = null;
          }}
        >
          Clear search
        </Link>
      )}
      <Button type="submit" variant="primary" aria-label="Search tenders" leadingIcon={Search}>
        Search<span className="sr-only sm:not-sr-only"> tenders</span>
      </Button>
      {pending && (
        <span role="status" className="sr-only">
          Searching tenders…
        </span>
      )}
    </form>
  );
}
