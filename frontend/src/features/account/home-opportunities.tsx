'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { accountRequest, AccountError } from './client';
import type { RecommendationItem } from './workspace-home';

export function HomeOpportunities() {
  const [items, setItems] = useState<RecommendationItem[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    void accountRequest<RecommendationItem[]>('recommendations?limit=3')
      .then((result) => {
        if (active) setItems(result);
      })
      .catch((problem: unknown) => {
        if (active && !(problem instanceof AccountError && problem.status === 401)) {
          setFailed(true);
        }
      });
    return () => {
      active = false;
    };
  }, []);
  if (!items && !failed) return null;
  return (
    <section className="border-t border-border py-10" aria-labelledby="opportunities-heading">
      <h2 id="opportunities-heading" className="text-2xl font-semibold tracking-tight">
        Personalized opportunities
      </h2>
      {failed && <p role="status">Recommendations are temporarily unavailable.</p>}
      {items?.length === 0 && (
        <p className="mt-2 text-muted-foreground">
          No matching tenders yet.{' '}
          <Link className="text-primary underline" href="/account/onboarding">
            Review your business profile
          </Link>
        </p>
      )}
      {!!items?.length && (
        <>
          <p className="mt-2 text-muted-foreground">
            Matches based on your business profile. Review eligibility for each tender.
          </p>
          <ul className="mt-4 grid gap-3 md:grid-cols-3">
            {items.map(({ tender, reasons }) => (
              <li key={tender.id} className="glass space-y-2 p-5">
                <Link
                  className="font-semibold text-primary hover:underline"
                  href={'/tenders/' + tender.id}
                >
                  {tender.title}
                </Link>
                {reasons.length > 0 && (
                  <p className="text-sm text-muted-foreground">{reasons.join(' · ')}</p>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
