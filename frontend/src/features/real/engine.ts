// Archived, single-contract minimum checks. Never use these examples for live bid decisions.
// PDF pages count from the cover, including preliminary pages in the 2023 notice.
export const fieldLabels = {
  turnover: 'Three-year average annual turnover in qualifying works (₹)',
  staff: 'Minimum daily payroll headcount over three years',
  experience: 'Meets the similar works conditions below',
  registrations: 'Holds PAN, EPF, ESI and GST registrations',
  legal: 'Permitted business structure under this notice',
  solvency: 'Has the required 40% solvency certificate',
  office: 'Can establish the required local office',
  financialHistory: 'Meets the five-year audited profit condition',
  electrical: 'Has the required Class A electrical licence and agency details',
  evidence: 'All submission documents ready',
};
type Field = keyof typeof fieldLabels;
type Declaration = Exclude<Field, 'turnover' | 'staff'>;
export type Profile = {
  id: string;
  name: string;
  category: 'Standard' | 'MSME' | 'Startup' | 'NSIC';
  turnover: number | null;
  staff: number | null;
} & Record<Declaration, boolean | null>;

export type Tender = {
  id: string;
  title: string;
  buyer: string;
  source: string;
  datesSource: string;
  published: string;
  deadline: string;
  amendment: string;
  value: number;
  valueLabel: string;
  emd: number;
  emdLabel: string;
  fields: Field[];
  questions: { question: string; answer: string; page: number }[];
  kind: 'composite' | 'civil';
};

export type Status =
  | 'Eligible'
  | 'Potentially eligible'
  | 'Not eligible'
  | 'Insufficient information'
  | 'Manual review required';
type Check = {
  title: string;
  state: 'Met' | 'Unmet' | 'Unknown' | 'Review';
  detail: string;
  page: number;
};
type Task = { text: string; page: number };
export type Assessment = {
  status: Status;
  checks: Check[];
  missing: string[];
  checklist: Task[];
  fee: number;
};

const qualified: Profile = {
  id: 'experienced',
  name: 'Experienced supplier',
  category: 'Standard',
  turnover: 24000000,
  staff: 42,
  experience: true,
  registrations: true,
  legal: true,
  solvency: true,
  office: true,
  financialHistory: true,
  electrical: true,
  evidence: true,
};
export const profiles: Profile[] = [
  {
    ...qualified,
    id: 'first',
    name: 'First-time bidder',
    turnover: 4200000,
    staff: 7,
    experience: false,
    solvency: null,
    financialHistory: null,
    electrical: null,
    evidence: false,
  },
  {
    ...qualified,
    id: 'msme',
    name: 'Established MSME',
    category: 'MSME',
    turnover: 16100000,
    staff: 25,
    evidence: false,
  },
  {
    ...qualified,
    id: 'startup',
    name: 'Startup',
    category: 'Startup',
    turnover: null,
    staff: null,
    experience: null,
    solvency: null,
    financialHistory: null,
    electrical: null,
    evidence: false,
  },
  qualified,
  {
    id: 'custom',
    name: 'Custom business profile',
    category: 'Standard',
    turnover: null,
    staff: null,
    experience: null,
    registrations: null,
    legal: null,
    solvency: null,
    office: null,
    financialHistory: null,
    electrical: null,
    evidence: null,
  },
];

const feeAnswer =
  'The non-refundable fee including GST is ₹10,000 for MSME, NSIC or startup bidders and ₹40,000 otherwise. This concession concerns the processing fee only.';
const base = 'https://iitk.ac.in/iwd/file/2023/2023_IITK_759606_1/';
const registrationFields: Field[] = ['experience', 'registrations', 'legal', 'solvency', 'office'];
export const tenders: Tender[] = [
  {
    kind: 'composite',
    id: 'AMC/27/06/2023-1',
    title: 'Annual repairs · Zones 5 and 6',
    buyer: 'IIT Kanpur',
    source: base + 'AMCRetenderZone56.pdf',
    datesSource: base + 'Bid-Auto-extension-corrigendum_AMC56.pdf#page=1',
    published: '27 Jun 2023',
    deadline: '11 Jul 2023, 6 pm IST',
    amendment:
      'Corrigendum 1 extended submission from 4 to 11 July 2023 at 6 pm. Opening moved from 5 to 12 July at 9 am. The clarification deadline stayed 3 July.',
    value: 24397800,
    valueLabel: '₹2,43,97,800 incl. GST',
    emd: 0,
    emdLabel: 'Declaration only',
    fields: ['turnover', ...registrationFields, 'financialHistory', 'electrical', 'evidence'],
    questions: [
      {
        question: 'How much EMD is due?',
        answer:
          'Use an earnest money declaration in place of a cash deposit. See page 16 for the technical upload list.',
        page: 5,
      },
      { question: 'Who pays a reduced fee?', answer: feeAnswer, page: 7 },
      {
        question: 'What turnover is needed?',
        answer:
          'Average at least ₹97,59,120 in composite or civil works over the last three consecutive financial years. Include CA-certified financial statements.',
        page: 17,
      },
      {
        question: 'Is an electrical licence required?',
        answer:
          'The electrical contractor needs a valid Class A licence. Provide the agency details at submission.',
        page: 18,
      },
      {
        question: 'What is the contract term?',
        answer:
          'One year, with up to two additional years based on performance. The price schedule covers one month.',
        page: 5,
      },
      {
        question: 'Does passing minimum checks guarantee qualification?',
        answer: 'No. The institute separately requires at least 75 out of 100 technical marks.',
        page: 19,
      },
    ],
  },
  {
    kind: 'civil',
    id: '17/Civil/D3/2024-25',
    title: 'Residential maintenance · Zones 1 and 2',
    buyer: 'IIT Kanpur',
    source: 'https://iitk.ac.in/iwd/file/2024/17-Civil-D3-2024-25/Tenderdocument.pdf',
    datesSource: 'https://iitk.ac.in/iwd/tenderhall.htm#:~:text=17%2FCivil%2FD3%2F2024%2D25',
    published: 'Unverified · see CPP portal (p. 8)',
    deadline: '8 Jan 2025, 3.30 pm IST',
    amendment:
      'No paired amendment verified for this notice. The IIT archive supplies the deadline. Check the CPP record for the complete history.',
    value: 14749284,
    valueLabel: '₹1,47,49,284 excl. GST',
    emd: 294986,
    emdLabel: '₹2,94,986',
    fields: ['turnover', 'staff', ...registrationFields, 'evidence'],
    questions: [
      {
        question: 'How much EMD is due?',
        answer:
          'The notice specifies ₹2,94,986. A processing fee reduction does not establish an EMD waiver.',
        page: 9,
      },
      { question: 'Who pays a reduced fee?', answer: feeAnswer, page: 9 },
      {
        question: 'What turnover is needed?',
        answer:
          'At least ₹73,74,642 on average in construction or maintenance over three consecutive years for this contract alone. Multiple annual repair bids require a combined calculation.',
        page: 21,
      },
      {
        question: 'Is an online EMD scan sufficient?',
        answer:
          'No. Deliver the original deposit receipt before technical bids open. Upload the scan with the technical bid.',
        page: 21,
      },
      {
        question: 'What is the contract term?',
        answer:
          'Twelve months with possible yearly extensions for up to two more years, subject to performance.',
        page: 6,
      },
      {
        question: 'How does technical scoring work?',
        answer:
          'The institute requires 60% overall and in each criterion. Its turnover scoring table starts at 100% of contract value, above the minimum application threshold.',
        page: 23,
      },
    ],
  },
];

export function sourcePage(tender: Tender, page: number) {
  return tender.source + '#page=' + page;
}

function rupees(amount: number) {
  return '₹' + amount.toLocaleString('en-IN', { maximumFractionDigits: 2 });
}

function documents(civil: boolean, fee: number): Task[] {
  const page = civil ? 20 : 16;
  const tasks = [
    civil ? 'Scan the ₹2,94,986 EMD instrument' : 'Sign the EMD declaration in section 6.1',
    'Attach proof of the ' + rupees(fee) + ' processing fee',
    'Collect GST proof or undertaking, EPF, ESI and PAN copies',
    'Prepare the non-debarment affidavit and bidder details',
    'Attach work performance, similar contracts and organisation details',
    'Include site inspection declaration and letter of transmittal',
    'Attach audited financial statements and solvency proof',
    ...(civil
      ? [
          'Include tender certificate, acceptance, CPWD-7 and signed integrity pact',
          'Declare service charges at or above 3.85%',
        ]
      : ['Include electrical agency details and Class A licence']),
    'Combine the technical documents in the specified PDF order',
  ].map((text) => ({ text, page }));
  if (civil)
    tasks.push({ text: 'Deliver original EMD receipt before technical opening', page: 21 });
  tasks.push({ text: 'Prepare the separate financial bid in BOQ format', page: civil ? 21 : 16 });
  return tasks;
}

// The status concerns only declared minimum conditions at the historical cutoff.
// Opening, technical scoring and award remain separate decisions by the issuer.
export function assess(tender: Tender, profile: Profile): Assessment {
  const civil = tender.kind === 'civil';
  const rulePage = civil ? 21 : 17;
  const fee = profile.category === 'Standard' ? 40000 : 10000;
  const checklist = documents(civil, fee);
  const checks: Check[] = [];
  const missing: string[] = [];
  const minTurnover = (tender.value * (civil ? 50 : 40)) / 100;
  const { turnover, staff } = profile;
  const validTurnover = turnover !== null && Number.isSafeInteger(turnover) && turnover >= 0;
  checks.push({
    title: 'Annual turnover',
    page: rulePage,
    state: !validTurnover ? 'Unknown' : turnover >= minTurnover ? 'Met' : 'Unmet',
    detail:
      (validTurnover
        ? rupees(turnover) + ' declared. '
        : 'Enter a nonnegative whole-rupee amount. ') +
      'Minimum ' +
      rupees(minTurnover) +
      ' (' +
      (civil ? '50%' : '40%') +
      '), averaged over three consecutive financial years in ' +
      (civil
        ? 'construction or maintenance for a single bid. Combine values if bidding on multiple annual works.'
        : 'composite or civil works.'),
  });
  if (!validTurnover) missing.push('CA-certified turnover records');
  if (civil) {
    const validStaff = staff !== null && Number.isSafeInteger(staff) && staff >= 0;
    checks.push({
      title: 'Daily staffing',
      page: 22,
      state: !validStaff ? 'Unknown' : staff > 20 ? 'Met' : 'Unmet',
      detail:
        (validStaff ? staff + ' declared. ' : 'Confirm headcount. ') +
        'More than 20 employees every day for the last three years.',
    });
    if (!validStaff) missing.push('Three-year staffing history to verify');
    if (validTurnover && turnover >= minTurnover && turnover < tender.value) {
      checks.push({
        title: 'Technical scoring',
        page: 23,
        state: 'Review',
        detail:
          'The minimum application threshold is met, but the marking table starts at 100% of estimated cost. Ask the issuer before relying on this result.',
      });
    }
  }
  function declaration(
    field: Declaration,
    title: string,
    detail: string,
    page: number,
    proof: string,
    uncertain = false,
  ) {
    const answer = profile[field];
    const state =
      answer === true ? 'Met' : answer === false ? (uncertain ? 'Review' : 'Unmet') : 'Unknown';
    checks.push({ title, state, page, detail });
    if (answer !== true) missing.push(proof);
  }
  declaration(
    'experience',
    'Similar works',
    'At least one project at 80%, two at 60% each or three at 40% each of estimated value. Count work within a one-year span. ' +
      (civil
        ? 'Civil maintenance in the seven years to publication. Also require a 40% job with a central or state department, central autonomous body or central public undertaking.'
        : 'Qualifying composite or civil maintenance completed from 1 April 2015 through 31 March 2022.'),
    civil ? 22 : 17,
    'Similar works completion and performance records',
  );
  declaration(
    'registrations',
    'Registrations',
    'PAN, EPF, ESI and GST are specified. Page ' +
      (civil ? 20 : 16) +
      ' allows a GST undertaking. Confirm any substitution with IIT Kanpur.',
    civil ? 22 : 17,
    'Registration certificates or confirmed alternative',
    true,
  );
  declaration(
    'legal',
    'Business structure',
    civil
      ? 'No joint venture, consortium or unregistered partnership.'
      : 'Joint ventures are excluded.',
    civil ? 22 : 17,
    'Entity and bidder declarations',
  );
  declaration(
    'solvency',
    'Solvency',
    'Certificate for 40% of the estimated value (' +
      rupees((tender.value * 40) / 100) +
      '). ' +
      (civil
        ? 'Page 20 also mentions net worth. Confirm any substitution with the issuer.'
        : 'Include with the technical bid.'),
    rulePage,
    'Solvency certificate',
    civil,
  );
  declaration(
    'office',
    'Local presence',
    civil
      ? 'Establish an accessible local office in Kanpur.'
      : 'Establish an accessible office at IIT Kanpur.',
    rulePage,
    'Confirm local office arrangements',
  );
  if (!civil) {
    declaration(
      'financialHistory',
      'Audited results',
      'At most two loss years in the five years ending 31 March 2022. Verify profit after tax and refer break-even years to the issuer.',
      17,
      'Audited profit and loss statements',
    );
    declaration(
      'electrical',
      'Electrical credentials',
      'Provide the electrical agency details and valid Class A licence. See also the self-qualified contractor provision on page 8.',
      18,
      'Electrical licence and agency credentials',
    );
  }
  if (profile.evidence !== true) missing.push('Complete technical PDF and separate price bid');
  const status: Status = checks.some((c) => c.state === 'Unmet')
    ? 'Not eligible'
    : checks.some((c) => c.state === 'Review')
      ? 'Manual review required'
      : checks.some((c) => c.state === 'Unknown')
        ? 'Insufficient information'
        : profile.evidence === true
          ? 'Eligible'
          : 'Potentially eligible';
  return { status, checks, missing, checklist, fee };
}
