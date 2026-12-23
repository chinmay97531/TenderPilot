'use client';

import {
  Trash2,
  Plus,
  ArrowLeft,
  SkipForward,
  Save,
  Pencil,
  RotateCcw,
  UserRound,
  Building2,
  FileCheck,
  Boxes,
  Wallet,
  Briefcase,
  Award,
  Settings,
  ClipboardCheck,
} from 'lucide-react';
import { useUnsaved } from './preferences';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';
import { BidderGuide } from './bidder-guide';
import { UserAvatar } from './avatar';
import { accountRequest } from './client';
import {
  accountNames,
  accountTypes,
  businessTypes,
  label,
  registrationNames,
  statusOptions,
  type Declaration,
  type Profile,
  type ProfileView,
  type UserAccount,
} from './types';

const steps = [
  'Account type',
  'Business details',
  'Registrations',
  'Products and services',
  'Financial details',
  'Experience',
  'Certifications',
  'Tender preferences',
  'Review profile',
];
const guidance = [
  'You can start as an individual and add a registered business later.',
  'Enter only information you know. A registered business profile needs a business name.',
  'Declare whether each registration is available. You can leave it unknown and update it later.',
  'List what you supply and where you can deliver or provide service.',
  'Turnover is compared only for the financial years stated in a tender. EMD budget is used for preparation guidance.',
  'Add only completed work you can describe accurately. A completed project does not automatically qualify as similar.',
  'Include scope and dates so expiry and applicability can be assessed.',
  'Preferences help find relevant public tenders. They do not determine eligibility.',
  'Review your declarations. You can edit them later and run a fresh assessment.',
];

function Text({
  title,
  value,
  change,
  type = 'text',
  required = false,
  step,
}: {
  title: string;
  value: string | null;
  change: (value: string) => void;
  type?: string;
  required?: boolean;
  step?: string;
}) {
  return (
    <label className="block min-w-0">
      {title}
      <input
        className="control block w-full"
        type={type}
        value={value ?? ''}
        required={required}
        min={type === 'number' ? 0 : undefined}
        step={step}
        maxLength={500}
        onChange={(event) => change(event.target.value)}
      />
    </label>
  );
}

function List({
  title,
  values,
  change,
}: {
  title: string;
  values: string[];
  change: (values: string[]) => void;
}) {
  return (
    <label className="block min-w-0">
      {title}
      <input
        className="control block w-full"
        defaultValue={values.join(', ')}
        onChange={(event) =>
          change(
            event.target.value
              .split(',')
              .map((item) => item.trim())
              .filter(Boolean)
              .slice(0, 30),
          )
        }
        placeholder="Separate items with commas"
      />
    </label>
  );
}

function Status({
  title,
  value,
  change,
}: {
  title: string;
  value: Declaration;
  change: (value: Declaration) => void;
}) {
  return (
    <label className="block">
      {title}
      <select
        className="control block w-full"
        value={value}
        onChange={(event) => change(event.target.value as Declaration)}
      >
        {statusOptions.map((item) => (
          <option value={item} key={item}>
            {label(item)}
          </option>
        ))}
      </select>
    </label>
  );
}

const clean = (value: string) => value.trim() || null;
const nullableNumber = (value: string) => (value ? Number(value) : null);

export function Onboarding({
  account,
  next = '/account/dashboard',
}: {
  account: UserAccount;
  next?: string;
}) {
  const router = useRouter();
  const [view, setView] = useState<ProfileView>();
  const [data, setData] = useState<Profile>();
  const [registerType, setType] = useState(account.account_type);
  const [step, setStep] = useState(1);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  const [savedType, setSavedType] = useState(account.account_type);
  const dirty = (!!view && view.data !== data) || registerType !== savedType;
  useUnsaved(dirty);
  useEffect(() => {
    let here = true;
    void accountRequest<ProfileView>('business-profile')
      .then((value) => {
        if (!here) return;
        setView(value);
        setData(value.data);
        setStep(value.data.completed ? 1 : value.data.step);
      })
      .catch((problem: Error) => {
        if (here) setError(problem.message);
      });
    return () => {
      here = false;
    };
  }, []);
  if (!view || !data)
    return error ? (
      <ErrorState message={error} onRetry={() => location.reload()} />
    ) : (
      <LoadingState layout="onboarding" label="Loading your business profile…" />
    );

  function adjust<K extends keyof Profile>(name: K, value: Profile[K]) {
    setData((previous) => (previous ? { ...previous, [name]: value } : previous));
  }
  async function save(destination: number, finished: boolean) {
    if (pending || !data || !view) return;
    setPending(true);
    setError('');
    setNotice('');
    try {
      if (registerType !== savedType) {
        await accountRequest('auth/me', 'PATCH', { account_type: registerType });
        setSavedType(registerType);
      }
      const values = { ...data, step: destination, completed: finished || data.completed };
      const saved = await accountRequest<ProfileView>('business-profile', 'PUT', {
        version: view.version,
        data: values,
      });
      setView(saved);
      setData(saved.data);
      setStep(destination);
      if (finished && next !== '/account/onboarding') router.replace(next);
      else setNotice(finished ? 'Business profile complete.' : 'Progress saved.');
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not save your progress.');
    } finally {
      setPending(false);
    }
  }
  const basic = data.business;
  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <header className="glass onboarding-banner space-y-3 p-5 sm:p-7">
        <div className="flex gap-3 items-center flex-wrap">
          <UserAvatar userId={account.id} name={account.full_name} size="medium" />
          <div className="min-w-0 mr-auto">
            <h1 className="text-3xl font-semibold">
              {data.completed ? 'Business profile' : 'Business onboarding'}
            </h1>
            <p>
              {[basic.name, basic.industry, basic.locations.join(', ')].filter(Boolean).join(' · ')}
            </p>
          </div>
          <Button leadingIcon={Pencil} disabled={pending} onClick={() => setStep(2)}>
            Edit profile
          </Button>
        </div>
        <p>
          Step {step} of {steps.length} · {steps[step - 1]}
        </p>
        <p className="text-sm text-muted-foreground">
          {view.complete_sections.length} of {view.available_sections} profile sections contain
          information.
        </p>
        <progress
          className="onboarding-progress"
          aria-label="Profile sections populated"
          value={view.complete_sections.length}
          max={view.available_sections || 1}
        />
        <nav aria-label="Onboarding steps" className="onboarding-steps">
          {steps.map((title, index) => (
            <Button
              type="button"
              variant={step === index + 1 ? 'primary' : 'ghost'}
              leadingIcon={
                [
                  UserRound,
                  Building2,
                  FileCheck,
                  Boxes,
                  Wallet,
                  Briefcase,
                  Award,
                  Settings,
                  ClipboardCheck,
                ][index]
              }
              key={title}
              aria-label={title}
              title={title}
              aria-current={step === index + 1 ? 'step' : undefined}
              disabled={pending}
              onClick={() => {
                if (step !== index + 1) setStep(index + 1);
              }}
            >
              <span className="sm:hidden" aria-hidden="true">
                {index + 1}
              </span>
              <span className="hidden sm:inline">{title}</span>
            </Button>
          ))}
        </nav>
      </header>
      <details open={!data.completed}>
        <summary className="cursor-pointer text-primary">First-time bidder guide</summary>
        <BidderGuide go={setStep} disabled={pending} />
      </details>
      <form
        className="glass workspace-panel space-y-5"
        key={step}
        onSubmit={(event) => {
          event.preventDefault();
          void save(Math.min(step + 1, 9), step === 9);
        }}
      >
        <h2 className="text-xl font-semibold">{steps[step - 1]}</h2>
        <p className="text-sm text-muted-foreground">{guidance[step - 1]}</p>
        {step === 1 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              Account type
              <select
                className="control block"
                value={registerType}
                onChange={(event) => setType(event.target.value as UserAccount['account_type'])}
              >
                {accountTypes.map((type) => (
                  <option key={type} value={type}>
                    {accountNames[type]}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex min-w-0 items-center gap-2 text-sm">
              <UserAvatar userId={account.id} name={account.full_name} />
              <span>
                {account.full_name} · {account.email}
              </span>
            </div>
            {(['phone', 'city', 'state'] as const).map((key) => (
              <Text
                key={key}
                title={label(key) + ' (optional)'}
                type={key === 'phone' ? 'tel' : 'text'}
                value={data.contact?.[key] ?? null}
                change={(value) => adjust('contact', { ...data.contact, [key]: clean(value) })}
              />
            ))}
          </div>
        )}
        {step === 2 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              Business type
              <select
                className="control block w-full"
                value={basic.business_type}
                onChange={(event) =>
                  adjust('business', {
                    ...basic,
                    business_type: event.target.value as Profile['business']['business_type'],
                  })
                }
              >
                {businessTypes.map((type) => (
                  <option key={type} value={type}>
                    {type === 'individual'
                      ? 'Individual without a registered business'
                      : label(type)}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              Business registration stage
              <select
                className="control block w-full"
                value={basic.registration_stage ?? 'unknown'}
                onChange={(event) =>
                  adjust('business', {
                    ...basic,
                    registration_stage: event.target.value as NonNullable<
                      Profile['business']['registration_stage']
                    >,
                  })
                }
              >
                <option value="unknown">Unknown or prefer to leave blank</option>
                <option value="planning">Planning to register</option>
                <option value="not_registered">Currently unregistered</option>
                <option value="registered">Registered business</option>
              </select>
            </label>
            <Text
              title="Business name"
              value={basic.name}
              required={basic.business_type !== 'individual'}
              change={(name) => adjust('business', { ...basic, name: clean(name) })}
            />
            <Text
              title="Industry"
              value={basic.industry}
              change={(industry) => adjust('business', { ...basic, industry: clean(industry) })}
            />
            <Text
              title="Business description"
              value={basic.description}
              change={(description) =>
                adjust('business', { ...basic, description: clean(description) })
              }
            />
            <List
              title="Primary activities"
              values={basic.activities}
              change={(activities) => adjust('business', { ...basic, activities })}
            />
            <List
              title="Operating locations"
              values={basic.locations}
              change={(locations) => adjust('business', { ...basic, locations })}
            />
            <Text
              title="Established on"
              type="date"
              value={basic.established_on}
              change={(value) => adjust('business', { ...basic, established_on: clean(value) })}
            />
            <Text
              title="Business website"
              type="url"
              value={basic.website}
              change={(value) => adjust('business', { ...basic, website: clean(value) })}
            />
            <Text
              title="Number of employees"
              type="number"
              value={basic.employees?.toString() ?? null}
              change={(value) => adjust('business', { ...basic, employees: nullableNumber(value) })}
            />
          </div>
        )}
        {step === 3 && (
          <div className="grid gap-3 sm:grid-cols-2">
            {(Object.keys(registrationNames) as (keyof typeof registrationNames)[]).map((kind) => {
              const current = data.registrations.find((entry) => entry.kind === kind) ?? {
                kind,
                status: 'unknown',
                expires_on: null,
                supporting_document: 'unknown',
              };
              const update = (entry: Profile['registrations'][number]) =>
                adjust('registrations', [
                  ...data.registrations.filter((other) => other.kind !== kind),
                  entry,
                ]);
              return (
                <fieldset className="space-y-2 rounded-xl border border-border p-3" key={kind}>
                  <legend className="px-1 font-medium">{registrationNames[kind]}</legend>
                  {kind === 'other' && (
                    <Text
                      title="Registration name"
                      value={current.label ?? null}
                      change={(value) => update({ ...current, label: clean(value) })}
                    />
                  )}
                  <Status
                    title={registrationNames[kind] + ' status'}
                    value={current.status}
                    change={(status) => update({ ...current, status })}
                  />
                  <Status
                    title={registrationNames[kind] + ' proof'}
                    value={current.supporting_document}
                    change={(supporting_document) => update({ ...current, supporting_document })}
                  />
                  <Text
                    title={registrationNames[kind] + ' expiry'}
                    type="date"
                    value={current.expires_on}
                    change={(value) => update({ ...current, expires_on: clean(value) })}
                  />
                </fieldset>
              );
            })}
          </div>
        )}
        {step === 4 && (
          <div className="grid gap-4 sm:grid-cols-2">
            {(
              [
                'product_categories',
                'service_categories',
                'products',
                'services',
                'manufacturing',
                'distribution',
                'delivery_locations',
                'service_locations',
                'installation',
                'maintenance',
                'manpower',
              ] as const
            ).map((field) => (
              <List
                key={field}
                title={label(field)}
                values={data.capabilities[field]}
                change={(items) => adjust('capabilities', { ...data.capabilities, [field]: items })}
              />
            ))}
            <Status
              title="OEM status"
              value={data.capabilities.oem}
              change={(oem) => adjust('capabilities', { ...data.capabilities, oem })}
            />
            <Status
              title="Authorized reseller status"
              value={data.capabilities.authorized_reseller}
              change={(authorized_reseller) =>
                adjust('capabilities', { ...data.capabilities, authorized_reseller })
              }
            />
          </div>
        )}
        {step === 5 && (
          <div className="space-y-4">
            {data.financials.turnover.map((row, index) => {
              const update = (patch: Partial<typeof row>) =>
                adjust('financials', {
                  ...data.financials,
                  turnover: data.financials.turnover.map((old, i) =>
                    i === index ? { ...old, ...patch } : old,
                  ),
                });
              return (
                <fieldset
                  key={index}
                  className="grid gap-3 rounded-xl border border-border p-3 sm:grid-cols-3"
                >
                  <legend className="px-1">Financial record {index + 1}</legend>
                  <Text
                    title="April–March starting year"
                    required
                    type="number"
                    value={row.start_year.toString()}
                    change={(value) => update({ start_year: Number(value) })}
                  />
                  <Text
                    title="Annual turnover (INR)"
                    required
                    type="number"
                    step="0.01"
                    value={row.turnover_inr}
                    change={(turnover_inr) => update({ turnover_inr })}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() =>
                      adjust('financials', {
                        ...data.financials,
                        turnover: data.financials.turnover.filter((_, i) => i !== index),
                      })
                    }
                    leadingIcon={Trash2}
                  >
                    Remove financial record
                  </Button>
                </fieldset>
              );
            })}
            <Button
              type="button"
              onClick={() =>
                adjust('financials', {
                  ...data.financials,
                  turnover: [
                    ...data.financials.turnover,
                    { start_year: new Date().getFullYear() - 2, turnover_inr: '' },
                  ],
                })
              }
              leadingIcon={Plus}
            >
              Add financial year
            </Button>
            {view.average_turnover_inr && (
              <p>Average of saved years: INR {view.average_turnover_inr}</p>
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              {(
                [
                  'working_capital_inr',
                  'emd_budget_inr',
                  'contract_limit_inr',
                  'net_worth_inr',
                ] as const
              ).map((field) => (
                <Text
                  key={field}
                  title={label(field)}
                  type="number"
                  step="0.01"
                  value={data.financials[field]}
                  change={(value) =>
                    adjust('financials', { ...data.financials, [field]: clean(value) })
                  }
                />
              ))}
              <Text
                title="Solvency notes"
                value={data.financials.solvency_notes}
                change={(value) =>
                  adjust('financials', { ...data.financials, solvency_notes: clean(value) })
                }
              />
              <Status
                title="Audited statements"
                value={data.financials.audited_statements}
                change={(audited_statements) =>
                  adjust('financials', { ...data.financials, audited_statements })
                }
              />
              <Status
                title="Turnover certificates"
                value={data.financials.turnover_certificates}
                change={(turnover_certificates) =>
                  adjust('financials', { ...data.financials, turnover_certificates })
                }
              />
            </div>
          </div>
        )}
        {step === 6 && (
          <div className="grid gap-4 sm:grid-cols-2">
            {(['operation_years', 'relevant_years'] as const).map((field) => (
              <Text
                key={field}
                title={label(field)}
                type="number"
                step="0.01"
                value={data.experience[field]}
                change={(value) =>
                  adjust('experience', { ...data.experience, [field]: clean(value) })
                }
              />
            ))}
            {(['government_contracts', 'private_contracts'] as const).map((field) => (
              <Text
                key={field}
                title={label(field)}
                type="number"
                value={data.experience[field]?.toString() ?? null}
                change={(value) =>
                  adjust('experience', { ...data.experience, [field]: nullableNumber(value) })
                }
              />
            ))}
            <List
              title="Product experience"
              values={data.experience.products}
              change={(products) => adjust('experience', { ...data.experience, products })}
            />
            <List
              title="Service experience"
              values={data.experience.services}
              change={(services) => adjust('experience', { ...data.experience, services })}
            />
            {data.experience.completed_projects.map((row, index) => {
              const update = (patch: Partial<typeof row>) =>
                adjust('experience', {
                  ...data.experience,
                  completed_projects: data.experience.completed_projects.map((r, i) =>
                    i === index ? { ...r, ...patch } : r,
                  ),
                });
              return (
                <fieldset
                  key={index}
                  className="grid gap-2 rounded-xl border border-border p-3 sm:col-span-2 sm:grid-cols-2"
                >
                  <legend className="px-1">Completed project {index + 1}</legend>
                  <Text
                    title="Project title"
                    required
                    value={row.title}
                    change={(title) => update({ title })}
                  />
                  <Text
                    title="Project scope"
                    required
                    value={row.scope}
                    change={(scope) => update({ scope })}
                  />
                  <label className="block">
                    Customer category
                    <select
                      className="control block"
                      value={row.customer_category}
                      onChange={(event) =>
                        update({
                          customer_category: event.target.value as typeof row.customer_category,
                        })
                      }
                    >
                      {['government', 'private', 'other'].map((value) => (
                        <option key={value} value={value}>
                          {label(value)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Text
                    title="Completion date"
                    required
                    type="date"
                    value={row.completed_on}
                    change={(completed_on) => update({ completed_on })}
                  />
                  <Text
                    title="Contract value (INR)"
                    type="number"
                    step="0.01"
                    value={row.value_inr}
                    change={(value) => update({ value_inr: clean(value) })}
                  />
                  {(
                    ['completion_certificate', 'purchase_order', 'performance_certificate'] as const
                  ).map((key) => (
                    <Status
                      key={key}
                      title={label(key)}
                      value={row[key]}
                      change={(value) => update({ [key]: value })}
                    />
                  ))}
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() =>
                      adjust('experience', {
                        ...data.experience,
                        completed_projects: data.experience.completed_projects.filter(
                          (_, i) => i !== index,
                        ),
                      })
                    }
                    leadingIcon={Trash2}
                  >
                    Remove project
                  </Button>
                </fieldset>
              );
            })}
            <Button
              type="button"
              onClick={() =>
                adjust('experience', {
                  ...data.experience,
                  completed_projects: [
                    ...data.experience.completed_projects,
                    {
                      title: '',
                      scope: '',
                      completed_on: '',
                      customer_category: 'other',
                      value_inr: null,
                      completion_certificate: 'unknown',
                      purchase_order: 'unknown',
                      performance_certificate: 'unknown',
                    },
                  ],
                })
              }
              leadingIcon={Plus}
            >
              Add completed project
            </Button>
          </div>
        )}
        {step === 7 && (
          <div className="space-y-3">
            {data.certifications.map((row, index) => {
              const update = (patch: Partial<typeof row>) =>
                adjust(
                  'certifications',
                  data.certifications.map((old, i) => (i === index ? { ...old, ...patch } : old)),
                );
              return (
                <fieldset
                  className="grid gap-3 rounded-xl border border-border p-3 sm:grid-cols-2"
                  key={index}
                >
                  <legend className="px-1">Certificate {index + 1}</legend>
                  <Text
                    title="Certification type"
                    required
                    value={row.kind}
                    change={(kind) => update({ kind })}
                  />
                  <Text
                    title="Issuing authority"
                    value={row.issuer}
                    change={(value) => update({ issuer: clean(value) })}
                  />
                  <Text
                    title="Product or service scope"
                    value={row.scope}
                    change={(value) => update({ scope: clean(value) })}
                  />
                  <Text
                    title="Issue date"
                    type="date"
                    value={row.issued_on}
                    change={(value) => update({ issued_on: clean(value) })}
                  />
                  <Text
                    title="Expiry date"
                    type="date"
                    value={row.expires_on}
                    change={(value) => update({ expires_on: clean(value) })}
                  />
                  <Status
                    title="Certificate status"
                    value={row.status}
                    change={(status) => update({ status })}
                  />
                  <Text
                    title="Certification notes"
                    value={row.notes}
                    change={(value) => update({ notes: clean(value) })}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() =>
                      adjust(
                        'certifications',
                        data.certifications.filter((_, i) => i !== index),
                      )
                    }
                    leadingIcon={Trash2}
                  >
                    Remove certification
                  </Button>
                </fieldset>
              );
            })}
            <Button
              type="button"
              onClick={() =>
                adjust('certifications', [
                  ...data.certifications,
                  {
                    kind: '',
                    issuer: null,
                    scope: null,
                    issued_on: null,
                    expires_on: null,
                    status: 'unknown',
                    notes: null,
                  },
                ])
              }
              leadingIcon={Plus}
            >
              Add certification
            </Button>
          </div>
        )}
        {step === 8 && (
          <div className="grid gap-4 sm:grid-cols-2">
            {(['industries', 'categories', 'locations'] as const).map((key) => (
              <List
                key={key}
                title={'Preferred ' + key}
                values={data.preferences[key]}
                change={(value) => adjust('preferences', { ...data.preferences, [key]: value })}
              />
            ))}
            <Text
              title="Minimum days before closing"
              type="number"
              value={data.preferences.minimum_days_to_close.toString()}
              change={(value) =>
                adjust('preferences', { ...data.preferences, minimum_days_to_close: Number(value) })
              }
            />
            {(['min_tender_value_inr', 'max_tender_value_inr'] as const).map((key) => (
              <Text
                key={key}
                title={
                  key === 'min_tender_value_inr'
                    ? 'Minimum preferred value (INR)'
                    : 'Maximum preferred value (INR)'
                }
                type="number"
                step="0.01"
                value={data.preferences[key] ?? null}
                change={(value) =>
                  adjust('preferences', { ...data.preferences, [key]: clean(value) })
                }
              />
            ))}
          </div>
        )}
        {step === 9 && (
          <dl className="space-y-2">
            <div>
              <dt className="font-medium">Account type</dt>
              <dd>{accountNames[registerType]}</dd>
            </div>
            <div>
              <dt className="font-medium">Business</dt>
              <dd>{basic.name || label(basic.business_type)}</dd>
            </div>
            <div>
              <dt className="font-medium">Profile sections on file</dt>
              <dd>
                {view.complete_sections.map(label).join(', ') || 'No optional declarations added'}
              </dd>
            </div>
          </dl>
        )}
        {error && <ErrorState message={error} />}
        {notice && <p role="status">{notice}</p>}
        <div className="flex flex-wrap gap-2">
          {step > 1 && (
            <Button
              type="button"
              variant="ghost"
              disabled={pending}
              onClick={() => setStep(step - 1)}
              leadingIcon={ArrowLeft}
            >
              Back
            </Button>
          )}
          <Button leadingIcon={Save} variant="primary" type="submit" disabled={pending}>
            {step === 9 ? 'Finish onboarding' : 'Save and continue'}
          </Button>
          {step >= 3 && step <= 8 && (
            <Button
              type="button"
              variant="ghost"
              disabled={pending}
              onClick={() => void save(step + 1, false)}
              leadingIcon={SkipForward}
            >
              Skip optional step
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            disabled={pending}
            onClick={() => void save(step, false)}
            leadingIcon={Save}
          >
            Save for later
          </Button>
          <Button
            leadingIcon={RotateCcw}
            disabled={!dirty || pending}
            onClick={() => {
              setType(savedType);
              setData(view.data);
              setError('');
              setNotice('Changes discarded.');
            }}
          >
            Cancel changes
          </Button>
          <Link href="/account/dashboard" className="self-center text-primary">
            Return to dashboard
          </Link>
        </div>
      </form>
    </div>
  );
}
