import { render, screen, within } from '@testing-library/react';
import type { AnchorHTMLAttributes, ReactNode } from 'react';
import { expect, it, vi } from 'vitest';
import { CatalogPagination } from './catalog-pager';

vi.mock('next/link', () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: ReactNode;
  } & AnchorHTMLAttributes<HTMLAnchorElement>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

it('renders the result range, current page, and adjacent page links', () => {
  render(
    <CatalogPagination
      page={2}
      pageSize={20}
      total={85}
      hrefForPage={(page) => `/tenders?q=solar&page=${page}&view=cards`}
    />,
  );

  const nav = screen.getByRole('navigation', { name: 'Tender results pages' });
  expect(nav).toHaveTextContent('Showing 21–40 of 85');

  const current = screen.getByRole('link', { name: 'Page 2' });
  expect(current).toHaveAttribute('aria-current', 'page');
  expect(current).toHaveAttribute('href', '/tenders?q=solar&page=2&view=cards#catalog-results');

  expect(screen.getByRole('link', { name: 'Previous' })).toHaveAttribute(
    'href',
    '/tenders?q=solar&page=1&view=cards#catalog-results',
  );
  expect(screen.getByRole('link', { name: 'Next' })).toHaveAttribute(
    'href',
    '/tenders?q=solar&page=3&view=cards#catalog-results',
  );
  expect(within(nav).getByRole('link', { name: 'Page 5' })).toHaveAttribute(
    'href',
    '/tenders?q=solar&page=5&view=cards#catalog-results',
  );
});

it('disables previous on the first page and hides when there are no results', () => {
  const { rerender } = render(
    <CatalogPagination
      page={1}
      pageSize={20}
      total={40}
      hrefForPage={(page) => `/tenders?page=${page}`}
    />,
  );

  expect(screen.getByText('Previous')).toHaveAttribute('aria-disabled', 'true');
  expect(screen.queryByRole('link', { name: 'Previous' })).toBeNull();
  expect(screen.getByRole('link', { name: 'Next' })).toHaveAttribute(
    'href',
    '/tenders?page=2#catalog-results',
  );

  rerender(
    <CatalogPagination
      page={1}
      pageSize={20}
      total={0}
      hrefForPage={(page) => `/tenders?page=${page}`}
    />,
  );
  expect(screen.queryByRole('navigation', { name: 'Tender results pages' })).toBeNull();
});
