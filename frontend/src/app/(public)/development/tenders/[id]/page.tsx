import { TenderDetails } from '@/features/tenders/tender-details';

export default async function DevelopmentTender({
  params,
}: PageProps<'/development/tenders/[id]'>) {
  return <TenderDetails tenderId={(await params).id} development />;
}
