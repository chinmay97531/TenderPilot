import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { BackendStatus } from '@/features/status/backend-status';

it.each([
  [200, 'Connected · ready'],
  [503, 'Connected · dependencies unavailable'],
])('renders API readiness from HTTP %i', async (status, label) => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: URL) =>
      url.pathname.endsWith('/health')
        ? Response.json({ status: 'ok' })
        : Response.json({ status: 'ready' }, { status }),
    ),
  );
  const queryClient = new QueryClient();
  render(
    <QueryClientProvider client={queryClient}>
      <BackendStatus />
    </QueryClientProvider>,
  );
  expect(await screen.findByText(label)).toBeInTheDocument();
});
