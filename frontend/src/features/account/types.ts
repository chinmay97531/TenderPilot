export const statusOptions = [
  'unknown',
  'available',
  'not_available',
  'in_progress',
  'expired',
  'not_applicable',
] as const;
export type Declaration = (typeof statusOptions)[number];
export const accountTypes = ['individual', 'owner', 'representative'] as const;
export const businessTypes = [
  'individual',
  'sole_proprietorship',
  'partnership',
  'llp',
  'private_limited',
  'public_limited',
  'other_registered',
] as const;
export const accountNames: Record<(typeof accountTypes)[number], string> = {
  individual: 'Individual',
  owner: 'Business owner',
  representative: 'Business representative',
};
export const registrationNames = {
  pan: 'PAN',
  gst: 'GST',
  udyam: 'Udyam',
  gem_seller: 'GeM seller',
  dpiit: 'DPIIT startup recognition',
  other: 'Other registration',
};
export type UserAccount = {
  id: string;
  email: string;
  full_name: string;
  account_type: (typeof accountTypes)[number];
  role?: 'user' | 'admin';
  google_linked?: boolean;
  verified_at: string | null;
};
export type Profile = {
  contact?: { phone?: string | null; city?: string | null; state?: string | null };
  business: {
    name: string | null;
    business_type: (typeof businessTypes)[number];
    registration_stage?: 'unknown' | 'planning' | 'not_registered' | 'registered';
    industry: string | null;
    description: string | null;
    activities: string[];
    locations: string[];
    established_on: string | null;
    website: string | null;
    employees: number | null;
  };
  registrations: {
    kind: keyof typeof registrationNames;
    status: Declaration;
    expires_on: string | null;
    supporting_document: Declaration;
    label?: string | null;
  }[];
  financials: {
    turnover: { start_year: number; turnover_inr: string }[];
    working_capital_inr: string | null;
    emd_budget_inr: string | null;
    contract_limit_inr: string | null;
    net_worth_inr: string | null;
    solvency_notes: string | null;
    audited_statements: Declaration;
    turnover_certificates: Declaration;
  };
  experience: {
    operation_years: string | null;
    relevant_years: string | null;
    products: string[];
    services: string[];
    government_contracts: number | null;
    private_contracts: number | null;
    completed_projects: {
      title: string;
      scope: string;
      customer_category: 'government' | 'private' | 'other';
      completed_on: string;
      value_inr: string | null;
      completion_certificate: Declaration;
      purchase_order: Declaration;
      performance_certificate: Declaration;
    }[];
  };
  capabilities: {
    product_categories: string[];
    service_categories: string[];
    products: string[];
    services: string[];
    manufacturing: string[];
    distribution: string[];
    delivery_locations: string[];
    service_locations: string[];
    installation: string[];
    maintenance: string[];
    manpower: string[];
    oem: Declaration;
    authorized_reseller: Declaration;
  };
  certifications: {
    kind: string;
    issuer: string | null;
    scope: string | null;
    issued_on: string | null;
    expires_on: string | null;
    status: Declaration;
    notes: string | null;
  }[];
  preferences: {
    industries: string[];
    categories: string[];
    locations: string[];
    minimum_days_to_close: number;
    min_tender_value_inr?: string | null;
    max_tender_value_inr?: string | null;
  };
  step: number;
  completed: boolean;
};
export type ProfileView = {
  version: number;
  data: Profile;
  complete_sections: string[];
  available_sections: number;
  average_turnover_inr: string | null;
};
export type Tender = {
  id: string;
  title: string;
  reference_number: string;
  closes_at: string | null;
  status?: string;
  tender_type?: string | null;
  source_key?: string;
  source_name?: string;
  organization?: string | null;
  category?: string | null;
  state?: string | null;
  estimated_value?: string | null;
  parent_reference?: string | null;
};
export type Citation = { title: string; url: string; page: number; quote: string };
export const checklistStates = [
  'not_started',
  'in_progress',
  'available',
  'needs_verification',
  'not_applicable',
] as const;
export type ChecklistState = (typeof checklistStates)[number];
export type Assessment = {
  id: string;
  profile_version: number;
  release_revision: number;
  created_at: string;
  stale: boolean;
  result: {
    overall: string;
    explanation: string;
    counts: Record<string, number>;
    findings: {
      id: string;
      title: string;
      category: string;
      classification: string;
      status: string;
      operator: string;
      required: string | null;
      declared: string | null;
      explanation: string;
      next_action: string;
      exemption: string | null;
      evidence: Citation[];
    }[];
    checklist: {
      id: string;
      title: string;
      applicability: string;
      classification: string;
      status: ChecklistState;
      exemption: string | null;
      notes: string | null;
      evidence: Citation[];
    }[];
    roadmap: {
      title: string;
      description: string;
      priority: string;
      requirement_id: string | null;
      deadline: string | null;
      completion: ChecklistState;
      evidence: Citation[];
    }[];
  };
};
export type EligibilityView = {
  status: 'ready' | 'closed_or_restricted' | 'profile_required' | 'evidence_unavailable';
  assessment: Assessment | null;
};
export const label = (text: string) =>
  text.replaceAll('_', ' ').replace(/^./, (initial) => initial.toUpperCase());
