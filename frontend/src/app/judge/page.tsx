import type { Metadata } from 'next';
import { JudgeTour } from '@/features/judge/judge-tour';

export const metadata: Metadata = {
  title: 'Judge experience | TenderPilot',
  description:
    'Review archived IIT Kanpur clauses, compare sample bidders and export a preparation checklist.',
};

export default function JudgePage() {
  return <JudgeTour />;
}
