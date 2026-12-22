import { describe, expect, it } from 'vitest';
import { assess, profiles, sourcePage, tenders, type Profile } from './engine';

const [composite, civil] = tenders;
const [first, msme, startup, supplier, custom] = profiles;

describe('Archived IIT Kanpur minimum-condition checks', () => {
  it.each(tenders)('checks the five declared profiles against $id', (notice) => {
    expect(assess(notice, first).status).toBe('Not eligible');
    expect(assess(notice, msme).status).toBe('Potentially eligible');
    expect(assess(notice, startup).status).toBe('Insufficient information');
    expect(assess(notice, supplier).status).toBe('Eligible');
    expect(assess(notice, custom).status).toBe('Insufficient information');
    expect(assess(notice, { ...supplier, registrations: false }).status).toBe(
      'Manual review required',
    );
  });

  it('keeps date changes attached to the correct contract', () => {
    expect(composite.datesSource).toContain('/2023_IITK_759606_1/');
    expect(composite.datesSource).toContain('corrigendum');
    expect(composite.amendment).toContain('4 to 11 July 2023');
    expect(composite.deadline).toContain('11 Jul 2023');
    expect(civil.deadline).toContain('8 Jan 2025');
    expect(civil.published).toContain('Unverified');
    expect(civil.datesSource).toContain('tenderhall.htm');
    expect(civil.amendment).toContain('No paired amendment');
  });

  it('checks the lower financial boundary separately from the technical marking table', () => {
    expect(assess(civil, { ...supplier, turnover: 7_374_641 }).status).toBe('Not eligible');
    const atMinimum = assess(civil, { ...supplier, turnover: 7_374_642 });
    expect(atMinimum.status).toBe('Manual review required');
    expect(atMinimum.checks).toContainEqual(
      expect.objectContaining({ page: 21, state: 'Met', title: 'Annual turnover' }),
    );
    expect(atMinimum.checks).toContainEqual(expect.objectContaining({ page: 23, state: 'Review' }));
    expect(assess(civil, { ...supplier, turnover: 14_749_284 }).status).toBe('Eligible');
    expect(assess(composite, { ...supplier, turnover: 9_759_119 }).status).toBe('Not eligible');
    expect(assess(composite, { ...supplier, turnover: 9_759_120 }).status).toBe('Eligible');
  });

  it('excludes irrelevant criteria and respects strict staffing wording', () => {
    expect(assess(civil, { ...supplier, staff: 20 }).status).toBe('Not eligible');
    expect(
      assess(civil, { ...supplier, staff: 21, electrical: false, financialHistory: false }).status,
    ).toBe('Eligible');
    expect(assess(composite, { ...supplier, staff: 1 }).status).toBe('Eligible');
    expect(assess(composite, { ...supplier, electrical: false }).status).toBe('Not eligible');
    expect(assess(composite, { ...supplier, financialHistory: false }).status).toBe('Not eligible');
    expect(composite.fields).not.toContain('staff');
    expect(civil.fields).not.toContain('electrical');
  });

  it.each([null, NaN, -1, 20.5, Infinity, Number.MAX_SAFE_INTEGER + 1])(
    'does not assume a valid declaration from %s',
    (n) => {
      expect(assess(civil, { ...supplier, staff: n }).status).toBe('Insufficient information');
      expect(assess(composite, { ...supplier, turnover: n }).status).toBe(
        'Insufficient information',
      );
    },
  );

  it('applies the fee reduction without giving an EMD or criteria waiver', () => {
    for (const category of ['MSME', 'NSIC', 'Startup'] as const) {
      const output = assess(civil, { ...first, category });
      expect(output.status).toBe('Not eligible');
      expect(output.fee).toBe(10000);
      expect(output.checklist.some((row) => row.text.includes('₹2,94,986'))).toBe(true);
      expect(output.checklist.some((row) => row.text.includes('₹10,000'))).toBe(true);
    }
    const standard = assess(composite, supplier);
    expect(standard.fee).toBe(40000);
    expect(standard.checklist.some((row) => row.text.includes('EMD declaration'))).toBe(true);
    expect(standard.checklist.some((row) => row.text.includes('₹2,94,986'))).toBe(false);
  });

  it('refers an ambiguous substitution and retains a known disqualifier over unknown fields', () => {
    const change: Profile = { ...supplier, solvency: false };
    const result = assess(civil, change);
    expect(result.status).toBe('Manual review required');
    expect(result.missing).toContain('Solvency certificate');
    expect(assess(composite, change).status).toBe('Not eligible');
    expect(assess(civil, { ...change, turnover: null, legal: false }).status).toBe('Not eligible');
  });

  it.each(tenders)('keeps evidence and readiness isolated for $id', (notice) => {
    const result = assess(notice, supplier);
    expect(result.missing).toEqual([]);
    expect(assess(notice, custom).missing.length).toBeGreaterThan(0);
    result.checklist.pop();
    expect(assess(notice, supplier).checklist.length).toBeGreaterThan(result.checklist.length);
    for (const row of [...notice.questions, ...result.checks, ...result.checklist]) {
      expect(row.page).toBeGreaterThanOrEqual(1);
      expect(row.page).toBeLessThanOrEqual(notice === civil ? 68 : 78);
      const link = new URL(sourcePage(notice, row.page));
      expect(link.origin).toBe('https://iitk.ac.in');
      expect(link.hash).toBe('#page=' + row.page);
    }
  });
});
