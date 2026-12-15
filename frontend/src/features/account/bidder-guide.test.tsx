import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { it, expect, vi } from 'vitest';
import { BidderGuide, outcomeTitle } from './bidder-guide';

it('provides optional guidance without declaring registration or claiming a waiver', async () => {
  const go = vi.fn();
  render(<BidderGuide go={go} disabled={false} />);
  const user = userEvent.setup();
  await user.click(screen.getByText(/New to bidding/));
  expect(screen.getAllByRole('checkbox')).toHaveLength(8);
  await user.click(screen.getByRole('checkbox', { name: 'I am an MSME' }));
  expect(screen.getByText(/Only a cited exemption/)).toBeVisible();
  expect(go).not.toHaveBeenCalled();
  await user.click(screen.getByRole('button', { name: 'Go to step 3' }));
  expect(go).toHaveBeenCalledWith(3);
  await user.click(screen.getByText('Tender terms explained'));
  expect(screen.getByText('OEM authorization')).toBeVisible();
});

it('never headlines stale or unknown results as eligible', () => {
  expect(outcomeTitle('potentially_eligible', true)).toBe('Assessment needs review');
  expect(outcomeTitle('new_state', false)).toBe('Assessment unavailable');
});
