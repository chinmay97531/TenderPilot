import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { BackendStatus } from '@/features/status/backend-status';

afterEach(() => vi.restoreAllMocks());

it.each([
  [200, 'Connected · ready'],
  [503, 'Connected · dependencies unavailable'],
])('renders API readiness from HTTP %i', async (status, label) => {
  const timeout = vi.spyOn(AbortSignal, 'timeout');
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
  expect(timeout.mock.calls).toEqual([[5000], [25_000]]);
});
