import { TenderCatalog } from '@/features/tenders/tender-catalog';

export default function DevelopmentCatalog({ searchParams }: PageProps<'/development/tenders'>) {
  return <TenderCatalog searchParams={searchParams} development />;
}
