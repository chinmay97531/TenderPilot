import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { ErrorState } from '@/components/ui/error-state';
import { LoadingState } from '@/components/ui/loading-state';

it('announces the loading message as status', () => {
  render(<LoadingState label="Checking API…" />);
  expect(screen.getByRole('status')).toHaveTextContent('Checking API…');
});

it('announces an error and runs the retry action', async () => {
  const retry = vi.fn();
  render(<ErrorState message="API check failed" onRetry={retry} />);
  expect(screen.getByRole('alert')).toHaveTextContent('API check failed');
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
  expect(retry).toHaveBeenCalledOnce();
});
