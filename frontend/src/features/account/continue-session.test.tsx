import { render, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ContinueSession } from './continue-session';

const { replace } = vi.hoisted(() => ({ replace: vi.fn() }));
vi.mock('next/navigation', () => ({ useRouter: () => ({ replace }) }));

afterEach(() => {
  vi.unstubAllGlobals();
  replace.mockClear();
});

it.each([
  [true, '/account/notifications'],
  [false, '/account/onboarding?next=%2Faccount%2Fnotifications'],
])('routes using the persisted profile completion state (%s)', async (completed, destination) => {
  const fetchProfile = vi.fn().mockResolvedValue(Response.json({ data: { completed } }));
  vi.stubGlobal('fetch', fetchProfile);
  render(<ContinueSession next="/account/notifications" />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith(destination));
  expect(fetchProfile).toHaveBeenCalledWith('/api/workspace/business-profile', expect.any(Object));
});
