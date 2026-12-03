import Link from 'next/link';
import { Search } from 'lucide-react';
import { Button } from '@/components/ui/button';

const inputStyle =
  'min-h-11 w-full rounded-lg border border-border bg-card px-3 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring';

const fields = [
  { name: 'reference', label: 'Tender reference', type: 'text' },
  { name: 'department', label: 'Department', type: 'text' },
  { name: 'category', label: 'Category', type: 'text' },
  { name: 'state', label: 'State', type: 'text' },
  { name: 'city', label: 'City', type: 'text' },
  { name: 'min_value', label: 'Minimum value (₹)', type: 'number' },
  { name: 'max_value', label: 'Maximum value (₹)', type: 'number' },
  { name: 'min_emd', label: 'Minimum deposit (₹)', type: 'number' },
  { name: 'max_emd', label: 'Maximum deposit (₹)', type: 'number' },
  { name: 'published_from', label: 'Published from', type: 'date' },
  { name: 'published_to', label: 'Published through', type: 'date' },
  { name: 'closing_from', label: 'Closes from', type: 'date' },
  { name: 'closing_to', label: 'Closes through', type: 'date' },
] as const;

const selects = [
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
      ['value', 'Highest estimated value'],
    ],
  },
] as const;

export function TenderFilters({ values }: { values: URLSearchParams }) {
  return (
    <form action="/tenders" method="get" className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="min-w-52 flex-1 space-y-1 text-sm font-medium">
          <span>Keyword search</span>
          <input
            name="q"
            defaultValue={values.get('q') ?? ''}
            maxLength={180}
            placeholder="Try a service, equipment, or bid number"
            className={inputStyle}
          />
        </label>
        <Button
          type="submit"
          className="bg-primary text-primary-foreground hover:bg-primary hover:opacity-90"
        >
          <Search size={17} aria-hidden="true" />
          Search tenders
        </Button>
      </div>
      <details
        open={[...values.keys()].some((key) => !['q', 'page'].includes(key))}
        className="rounded-xl border border-border bg-card p-4 sm:p-5"
      >
        <summary className="w-fit cursor-pointer text-sm font-semibold">
          Filters and sorting
        </summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {selects.map(({ name, label, options }) => (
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
          {fields.map(({ name, label, type }) => (
            <label key={name} className="space-y-1 text-sm font-medium">
              <span>{label}</span>
              <input
                name={name}
                type={type}
                defaultValue={values.get(name) ?? ''}
                min={type === 'number' ? 0 : undefined}
                step={type === 'number' ? '0.01' : undefined}
                maxLength={type === 'text' ? 120 : undefined}
                className={inputStyle}
              />
            </label>
          ))}
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-5">
          <Button type="submit">Apply filters</Button>
          <Link href="/tenders" className="text-sm font-semibold text-primary underline">
            Clear filters
          </Link>
        </div>
      </details>
    </form>
  );
}
