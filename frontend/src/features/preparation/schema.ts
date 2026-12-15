import { z } from 'zod';

const text = z.string();
const nullable = text.nullable();

export const citation = z.object({ title: text, url: text, page: z.number(), quote: text });
export const task = z.object({
  id: text,
  requirement_id: nullable,
  eligibility_status: nullable.optional(),
  revision: z.number().nullable(),
  title: text,
  description: text,
  category: text,
  classification: text,
  next_action: text,
  citations: z.array(citation),
  exemption: nullable,
  dependencies: z.array(text),
  document_ids: z.array(text),
  deadline: nullable,
  state: text,
  notes: text,
  change: text,
  material: text,
  status: text,
  blockers: z.array(text),
});
export const document = z.object({
  id: text,
  title: text,
  task_ids: z.array(text),
  availability: text,
  status: text,
  spec: z.object({ financial_year: z.number().nullable(), expiry_required: z.boolean() }),
  expiry: nullable,
  self_checked: z.boolean(),
  notes: text,
});
const obligation = z.object({
  name: text,
  task_id: text,
  kind: text,
  stage: text,
  treatment: text,
  amount_inr: nullable,
  citations: z.array(citation),
  treatment_note: nullable,
  exempt: z.boolean(),
});
const milestone = z.object({
  id: text,
  title: text,
  kind: text,
  at: text,
  official: z.boolean(),
  citations: z.array(citation),
});
const summary = z.object({ id: z.uuid(), title: text, updated_at: text, archived_at: nullable });
export const dashboard = z.object({
  id: z.uuid(),
  version: z.number(),
  revision: z.number(),
  assessment_id: z.uuid(),
  created_at: text,
  updated_at: text,
  archived_at: nullable,
  stale: z.boolean(),
  current_deadline: nullable,
  evaluated_at: text,
  plan: z.object({
    title: text,
    reference: nullable,
    profile_name: nullable,
    profile_structure: text,
    first_time_bidder: z.boolean(),
    assessment_status: text,
    assessed_at: text,
    coverage_complete: z.boolean(),
    conflicts: z.number(),
    deadline: nullable,
    documents: z.array(document),
    milestones: z.array(milestone),
    source_versions: z.array(z.uuid()),
  }),
  tasks: z.array(task),
  finance: z.object({
    obligations: z.array(obligation),
    upfront_expenses_inr: text,
    upfront_refundable_inr: text,
    conditional: z.number(),
    unknown: z.number(),
    working_capital_inr: nullable,
  }),
  readiness: z.object({
    status: text,
    mandatory: z.number(),
    completed: z.number(),
    blockers: z.array(text),
  }),
});
export const collection = z.object({
  has_profile: z.boolean(),
  deadline_passed: z.boolean(),
  can_start: z.boolean(),
  active: dashboard.nullable(),
  archived: z.array(summary),
});
export const versions = z.array(z.object({ version: z.number(), captured_at: text }));
export const historicalPlan = z.object({
  version: z.number(),
  plan: z.object({
    deadline: nullable,
    assessment_status: text,
    tasks: z.array(task.omit({ status: true, blockers: true })),
    documents: z.array(document),
    obligations: z.array(obligation),
  }),
});

export type Dashboard = z.output<typeof dashboard>;
export type Collection = z.output<typeof collection>;
export type Task = z.output<typeof task>;
export type Document = z.output<typeof document>;
export type Citation = z.output<typeof citation>;
