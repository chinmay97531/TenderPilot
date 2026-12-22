import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it } from 'vitest';
import { snapshot } from '@/features/judges/snapshot';
import Judges from './page';

it('offers distinct paths, direct evidence and an expandable reproduction guide', async () => {
  const user = userEvent.setup();
  render(<Judges />);
  expect(screen.getByRole('link', { name: 'Try interactive demo' })).toHaveAttribute(
    'href',
    '/real',
  );
  expect(screen.getByRole('link', { name: 'Simulate an amendment' })).toHaveAttribute(
    'href',
    '/demo',
  );
  const stages = screen.getByRole('list', { name: 'Codex lifecycle' });
  const links = within(stages).getAllByRole('link');
  expect(links).toHaveLength(8);
  for (const link of links) {
    expect(link.getAttribute('href')).toMatch(
      /^https:\/\/github\.com\/chinmay97531\/TenderPilot\/blob\/[0-9a-f]{40}\/docs\//,
    );
  }
  expect(screen.getByText(/reviewer still needs/)).toBeVisible();
  const toggle = screen.getByText('Architecture and reproduction');
  expect(screen.getByText(/make model-eval-offline/)).not.toBeVisible();
  await user.click(toggle);
  expect(screen.getByText(/make model-eval-offline/)).toBeVisible();
});

it('changes measured times and query counts with notice volume', async () => {
  const user = userEvent.setup();
  render(<Judges />);
  const sizes = within(screen.getByRole('group', { name: 'Synthetic notices' }));
  for (const row of snapshot.dispatch) {
    const choice = sizes.getByRole('button', { name: row.size / 1000 + 'k' });
    choice.focus();
    await user.keyboard(' ');
    expect(sizes.getAllByRole('button', { pressed: true })).toEqual([choice]);
    for (const sample of [row.before, row.after]) {
      expect(screen.getByText(sample.p95.toLocaleString('en-IN') + ' ms')).toBeVisible();
    }
    expect(screen.getByText(/SQL calls per dispatch/)).toHaveTextContent(
      row.after.sql.min + '–' + row.after.sql.max,
    );
  }
});

it('compares the same model order for each effort and discloses the limited sample', async () => {
  const user = userEvent.setup();
  render(<Judges />);
  const picker = within(screen.getByRole('group', { name: 'Codex reasoning effort' }));
  for (const name of ['Low', 'Medium', 'High']) {
    await user.click(picker.getByRole('button', { name }));
    const rows = snapshot.runs.filter((row) => row.effort === name.toLowerCase());
    expect(rows).toHaveLength(2);
    const labels = screen.getAllByText(/^gpt-/);
    rows.forEach((row, i) => {
      expect(labels[i]).toHaveTextContent(row.model);
      expect(labels[i].parentElement).toHaveTextContent(
        row.seconds + ' s · ' + row.passed + ' tests passed',
      );
    });
  }
  expect(screen.getByText(/too few to rank speed/)).toBeVisible();
});
