import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { it, expect } from 'vitest';
import { snapshot } from '@/features/judges/snapshot';
import { Ledger } from './ledger';

it('keeps every original review and never assigns a trial configuration to an unknown stage', async () => {
  const user = userEvent.setup();
  render(<Ledger />);
  expect(screen.getAllByRole('button')).toHaveLength(8);
  for (const row of snapshot.ledger) {
    await user.click(screen.getByRole('button', { name: row.stage }));
    expect(screen.getByText(row.review)).toBeVisible();
    expect(screen.getByText(row.result)).toBeVisible();
    if (row.model === 'unknown' && row.effort === 'unknown')
      expect(screen.getAllByText('Unavailable')).toHaveLength(2);
  }
});
