import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';

vi.mock('./retrieval-actions', () => ({
  searchDocuments: vi.fn().mockResolvedValue({ passages: [] }),
  rebuildIndex: vi.fn(),
}));

import { IndexPanel, SearchPanel } from './retrieval-panel';

const tender = '118438ce-1134-4cf7-a80d-e86162f3fa36';

it('shows partial indexing and the empty search response', async () => {
  render(<SearchPanel tender={tender} ready={1} pending={2} />);
  expect(screen.getByText('1 indexed version · 2 queued or processing')).toBeInTheDocument();
  await userEvent.type(screen.getByRole('textbox', { name: 'Search passages' }), 'earnest money');
  await userEvent.click(screen.getByRole('button', { name: 'Search documents' }));
  expect(await screen.findByText('No matching indexed passages.')).toBeInTheDocument();
});

it('reports a failed embedding batch and shows the protected retry action', () => {
  render(
    <IndexPanel
      tender={tender}
      document={tender}
      version={tender}
      index={{
        extraction: 'partial',
        provider_available: true,
        can_rebuild_ready: true,
        job: {
          status: 'failed',
          chunks_built: true,
          chunk_count: 4,
          embedded_count: 1,
          error_code: 'embedding_unavailable',
        },
      }}
    />,
  );
  expect(screen.getByRole('alert')).toHaveTextContent('embedding unavailable');
  expect(screen.getByText('Embeddings 1 / 4')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Rebuild index' })).toBeEnabled();
});
