import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { ChecklistPreview, OnboardingPreview, VaultPreview } from './preview-interactions';

it('updates example preparation progress from checked tasks', () => {
  render(<ChecklistPreview />);
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '1');
  fireEvent.click(screen.getByRole('checkbox', { name: 'Verify bid security requirements' }));
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '2');
});

it('keeps onboarding choices when navigating between steps', () => {
  render(<OnboardingPreview />);
  expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
  fireEvent.click(screen.getByRole('radio', { name: 'Individual applicant' }));
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
  expect(screen.getByRole('group', { name: 'Sectors of interest' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Back' }));
  expect(screen.getByRole('radio', { name: 'Individual applicant' })).toBeChecked();
});

it('filters example documents and keeps uploads disabled', () => {
  render(<VaultPreview />);
  expect(screen.getByRole('button', { name: 'Choose a file' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Certificate' } });
  expect(screen.getByText('Technical Certificate.pdf')).toBeInTheDocument();
  expect(screen.queryByText('Business Registration.pdf')).not.toBeInTheDocument();
});
