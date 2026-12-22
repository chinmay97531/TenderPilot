import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  test: {
    // Bound concurrent jsdom environments on developer and CI runners.
    maxWorkers: 3,
    environment: 'jsdom',
    setupFiles: ['./vitest.setup.ts'],
  },
});
