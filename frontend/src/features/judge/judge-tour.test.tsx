import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { assess, profiles, tenders } from '@/features/real/engine';
import { report } from '@/features/real/report';
import { JudgeTour } from './judge-tour';
import { discover, plan } from './scenario';

describe('Anonymous judge experience', () => {
  it('separates closed archive matches from active requests and the water pump sample', () => {
    expect(discover('Find active Kanpur maintenance tenders').matches).toEqual([]);
    expect(
      discover('Find water pump tenders suitable for a first-time small business').matches,
    ).toEqual([]);
    const found = discover('Show me residential maintenance tenders for an MSME');
    expect(found.matches[0].tender).toEqual(tenders[1]);
    expect(found.profile).toEqual(profiles[1]);
  });
  it.each(tenders)('keeps each original checklist item once when exporting $id', async (tender) => {
    const result = assess(tender, profiles[0]);
    const groups = plan(tender, result);
    expect(groups).toHaveLength(5);
    const checklist = groups.flatMap((group) => group.tasks);
    expect(checklist).toEqual(expect.arrayContaining(result.checklist));
    expect(new Set(checklist.map((t) => t.text)).size).toEqual(result.checklist.length + 3);
    const pdf = await report(tender, profiles[0], { ...result, checklist }, [
      groups[3].tasks[0].text,
    ]);
    expect(pdf.type).toBe('application/pdf');
    expect(pdf.size).toBeGreaterThan(1000);
  });
  it('keeps review offline until requested, tracks page selection and isolates bidder progress', async () => {
    const user = userEvent.setup();
    render(<JudgeTour />);
    const click = (name: string) => user.click(screen.getByRole('button', { name }));
    const first = () => screen.getAllByRole('checkbox')[0];
    await click('Next');
    expect(screen.getByText('Archived analysis ready')).toBeVisible();
    await click('Next');
    expect(screen.getByText(/Not eligible/)).toBeVisible();
    await click('Next');
    await click('What turnover is needed?');
    expect(screen.getByRole('link', { name: 'Open PDF page 17' })).toHaveAttribute(
      'href',
      tenders[0].source + '#page=17',
    );
    expect(document.querySelector('iframe')).toBeNull();
    await click('Next');
    await user.click(first());
    await click('Qualify');
    await user.selectOptions(screen.getByRole('combobox'), 'msme');
    await click('Prepare');
    expect(first()).not.toBeChecked();
    await click('Qualify');
    await user.selectOptions(screen.getByRole('combobox'), 'first');
    await click('Prepare');
    expect(first()).toBeChecked();
    await click('Skip to end');
    expect(screen.getByRole('link', { name: 'Explore tenders' })).toHaveAttribute(
      'href',
      '/tenders',
    );
    await click('Replay');
    await click('Prepare');
    expect(first()).not.toBeChecked();
  });
});
