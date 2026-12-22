import { profiles, tenders, type Assessment, type Tender } from '@/features/real/engine';

const terms = (text: string): string[] => text.toLowerCase().match(/[a-z0-9]+/g) ?? [];
const intent = new Set(
  terms(
    'find show me search for is do are required which what how need can has have who pay much a the suitable to in near of my on and with first time small business supplier bidder tenders tender jobs startup msme bids contracts at i am an looking',
  ),
);

// Tiny, local keyword index. Only the two archived notices are searchable here.
export function discover(query: string) {
  const tokens = terms(query);
  const words = [...new Set(tokens.filter((word) => !intent.has(word)))];
  const profile = tokens.includes('first')
    ? profiles[0]
    : tokens.includes('startup')
      ? profiles[2]
      : tokens.includes('msme')
        ? profiles[1]
        : undefined;
  const matches = tenders
    .flatMap((tender) => {
      const index = terms(
        [
          tender.title,
          tender.buyer,
          tender.id,
          tender.kind,
          'civil works maintenance closed archive',
          ...tender.questions.map((q) => q.question),
        ].join(' '),
      );
      const hits = words.filter((word) => index.includes(word) || index.includes(word + 's'));
      return (words.length && !hits.length) ||
        words.some((word) => ['active', 'open', 'live'].includes(word))
        ? []
        : [{ tender, hits }];
    })
    .sort((a, b) => b.hits.length - a.hits.length);
  return { profile, matches };
}

export function plan(tender: Tender, result: Assessment) {
  const tasks = result.checklist;
  const financial = tasks.filter(({ text }) => /EMD|fee|financial/.test(text));
  const technical = tasks.filter(({ text }) =>
    /electrical|work performance|service charges|technical documents/.test(text),
  );
  // Page zero denotes the separate schedule, never an original notice page.
  const notice = (text: string) => ({ text, page: 0 });
  return [
    {
      group: 'Mandatory documents',
      tasks: tasks.filter((t) => !financial.includes(t) && !technical.includes(t)),
    },
    { group: 'Financial requirements', tasks: financial },
    { group: 'Technical requirements', tasks: technical },
    {
      group: 'Important deadlines',
      tasks: [notice('Confirm final submission cutoff · ' + tender.deadline)],
    },
    {
      group: 'Outstanding clarifications',
      tasks: [
        {
          text: 'Confirm technical scoring separately with the issuer',
          page: tender.questions.at(-1)!.page,
        },
        notice(
          tender.kind === 'civil'
            ? 'Verify any amendments on the CPP portal'
            : 'Check the unchanged clarification cutoff in Corrigendum 1',
        ),
      ],
    },
  ];
}
