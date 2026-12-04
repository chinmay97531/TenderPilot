import { TenderDetails } from '@/features/tenders/tender-details';

export default async function TenderPage({ params }: PageProps<'/tenders/[id]'>) {
  return <TenderDetails tenderId={(await params).id} />;
}
