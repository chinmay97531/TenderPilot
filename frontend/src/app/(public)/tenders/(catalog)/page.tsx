import type { Metadata } from 'next';
import { TenderCatalog } from '@/features/tenders/tender-catalog';

export const metadata: Metadata = { title: 'Explore tenders | TenderPilot' };

export default function ExploreTenders({ searchParams }: PageProps<'/tenders'>) {
  return <TenderCatalog searchParams={searchParams} />;
}
