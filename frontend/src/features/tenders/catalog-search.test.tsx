import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { CatalogSearch } from './catalog-search';

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
vi.mock('next/navigation', () => ({ useRouter: () => router }));

it('debounces edits, preserves filters and layout, and resets pagination', () => {
  vi.useFakeTimers();
  try {
    render(<CatalogSearch filters="department=Works&page=3&page_size=10" view="cards" />);
    const input = screen.getByRole('textbox', { name: 'Keyword or tender reference' });
    fireEvent.change(input, { target: { value: 'sol' } });
    act(() => vi.advanceTimersByTime(200));
    fireEvent.change(input, { target: { value: 'solar' } });
    act(() => vi.advanceTimersByTime(399));
    expect(router.replace).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(1));
    expect(router.replace).toHaveBeenCalledExactlyOnceWith(
      '/tenders?department=Works&page_size=10&q=solar&view=cards',
      { scroll: false },
    );
  } finally {
    vi.useRealTimers();
    vi.clearAllMocks();
  }
});

it('submits immediately and cancels queued navigation on submit or unmount', () => {
  vi.useFakeTimers();
  try {
    const { unmount } = render(<CatalogSearch filters="status=active" view="list" />);
    const input = screen.getByRole('textbox', { name: 'Keyword or tender reference' });
    fireEvent.change(input, { target: { value: 'water' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search tenders' }));
    act(() => vi.advanceTimersByTime(500));
    expect(router.push).toHaveBeenCalledExactlyOnceWith('/tenders?status=active&q=water');
    fireEvent.change(input, { target: { value: 'meter' } });
    unmount();
    act(() => vi.advanceTimersByTime(500));
    expect(router.replace).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
    vi.clearAllMocks();
  }
});
