import { Dialog } from '@/components/ui/dialog';
import { ChevronDown, RotateCcw, SlidersHorizontal } from 'lucide-react';
import { catalogHref } from './catalog-navigation';
import Link from 'next/link';
import { Button } from '@/components/ui/button';

const inputStyle = 'control';

export const fields = [
  { name: 'reference', label: 'Tender reference', type: 'text' },
  { name: 'organization', label: 'Buyer organization', type: 'text' },
  { name: 'ministry', label: 'Ministry', type: 'text' },
  { name: 'department', label: 'Department', type: 'text' },
  { name: 'category', label: 'Category', type: 'text' },
  { name: 'state', label: 'State', type: 'text' },
  { name: 'city', label: 'City', type: 'text' },
  { name: 'min_value', label: 'Minimum value (₹)', type: 'number' },
  { name: 'max_value', label: 'Maximum value (₹)', type: 'number' },
  { name: 'min_emd', label: 'Minimum deposit (₹)', type: 'number' },
  { name: 'max_emd', label: 'Maximum deposit (₹)', type: 'number' },
  { name: 'imported_from', label: 'Imported from', type: 'date' },
  { name: 'imported_to', label: 'Imported through', type: 'date' },
  { name: 'published_from', label: 'Published from', type: 'date' },
  { name: 'published_to', label: 'Published through', type: 'date' },
  { name: 'closing_from', label: 'Closes from', type: 'date' },
  { name: 'closing_to', label: 'Closes through', type: 'date' },
] as const;

export const selects = [
  {
    name: 'is_boq',
    label: 'BOQ indicator',
    options: [
      ['', 'Any'],
      ['true', 'BOQ indicated'],
      ['false', 'Explicitly no BOQ'],
    ],
  },
  {
    name: 'is_custom',
    label: 'Custom bid indicator',
    options: [
      ['', 'Any'],
      ['true', 'Custom indicated'],
      ['false', 'Explicitly no custom flag'],
    ],
  },
  {
    name: 'tender_type',
    label: 'Tender type',
    options: [
      ['', 'All types'],
      ['bid', 'Regular bid'],
      ['reverse_auction', 'Reverse auction'],
    ],
  },
  {
    name: 'status',
    label: 'Tender status',
    options: [
      ['', 'Any status'],
      ['active', 'Open by deadline'],
      ['expired', 'Closed'],
      ['cancelled', 'Cancelled'],
      ['unknown', 'Status unavailable'],
    ],
  },
  {
    name: 'source',
    label: 'Source',
    options: [
      ['', 'All sources'],
      ['gem', 'GeM'],
    ],
  },
  {
    name: 'msme_exemption',
    label: 'Published MSME exemption',
    options: [
      ['', 'Any'],
      ['true', 'Explicitly available'],
      ['false', 'Explicitly unavailable'],
    ],
  },
  {
    name: 'sort',
    label: 'Sort by',
    options: [
      ['closing', 'Closing earliest'],
      ['recent', 'Recently published'],
      ['imported', 'Recently imported'],
      ['observed', 'Recently observed'],
      ['value', 'Highest estimated value'],
    ],
  },
] as const;

function FilterForm({
  values,
  view,
  base,
}: {
  values: URLSearchParams;
  view: string;
  base: string;
}) {
  const quickSelects = ['sort', 'status'];
  const quickFields = ['category', 'organization', 'department', 'state', 'closing_to'];
  const availableSelects = selects.filter(
    ({ name }) => base !== '/tenders' || !['is_boq', 'is_custom'].includes(name),
  );
  const availableFields = fields.filter(({ name }) => name !== 'ministry' || base !== '/tenders');

  function group(quick: boolean) {
    return (
      <div className="filter-fields grid gap-3 min-[430px]:grid-cols-2 xl:grid-cols-1">
        {availableSelects
          .filter(({ name }) => quickSelects.includes(name) === quick)
          .map(({ name, label, options }) => (
            <label key={name} className="space-y-1 text-sm font-medium">
              <span>{label}</span>
              <select
                name={name}
                defaultValue={values.get(name) ?? options[0][0]}
                className={inputStyle}
              >
                {options.map(([value, text]) => (
                  <option key={value} value={value}>
                    {text}
                  </option>
                ))}
              </select>
            </label>
          ))}
        {availableFields
          .filter(({ name }) => quickFields.includes(name) === quick)
          .map(({ name, label, type }) => (
            <label key={name} className="space-y-1 text-sm font-medium">
              <span>{label}</span>
              <input
                name={name}
                type={type}
                defaultValue={values.get(name) ?? ''}
                min={type === 'number' ? 0 : undefined}
                step={type === 'number' ? '0.01' : undefined}
                maxLength={
                  type === 'text'
                    ? name === 'department' || name === 'ministry' || name === 'organization'
                      ? 240
                      : name === 'reference' || name === 'category'
                        ? 180
                        : 120
                    : undefined
                }
                className={inputStyle}
              />
            </label>
          ))}
      </div>
    );
  }

  return (
    <form action={base} className="space-y-4">
      {values.has('q') && <input type="hidden" name="q" value={values.get('q') ?? ''} />}
      {values.has('page_size') && (
        <input name="page_size" type="hidden" value={values.get('page_size') ?? ''} />
      )}
      {view === 'cards' && <input type="hidden" name="view" value="cards" />}
      {group(true)}
      <details
        className="border-y border-border py-1"
        open={
          availableSelects.some(({ name }) => !quickSelects.includes(name) && values.has(name)) ||
          availableFields.some(({ name }) => !quickFields.includes(name) && values.has(name))
        }
      >
        <summary className="filter-summary">
          More filters <ChevronDown size={15} aria-hidden="true" className="ml-auto" />
        </summary>
        <div className="pb-3">{group(false)}</div>
      </details>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" leadingIcon={SlidersHorizontal}>
          Apply filters
        </Button>
        <Link
          href={catalogHref(new URLSearchParams(), view, {}, base)}
          data-dialog-close
          className="inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
        >
          <RotateCcw size={15} aria-hidden="true" className="mr-2" /> Clear all
        </Link>
      </div>
    </form>
  );
}

export function TenderFilters({
  values,
  view,
  base = '/tenders',
}: {
  values: URLSearchParams;
  view: string;
  base?: string;
}) {
  return (
    <>
      <aside className="glass hidden min-w-0 self-start p-4 xl:block" aria-label="Catalog filters">
        <details open>
          <summary className="filter-summary">
            <SlidersHorizontal size={16} aria-hidden="true" />
            Filters and sorting
            <ChevronDown size={15} aria-hidden="true" className="ml-auto" />
          </summary>
          <FilterForm values={values} view={view} base={base} />
        </details>
      </aside>
      <div className="xl:hidden">
        <Dialog
          title="Filters and sorting"
          trigger={
            <>
              <SlidersHorizontal size={16} aria-hidden="true" /> Filters and sorting
            </>
          }
        >
          <FilterForm values={values} view={view} base={base} />
        </Dialog>
      </div>
    </>
  );
}
