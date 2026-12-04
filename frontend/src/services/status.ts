import { z } from 'zod';
import { ApiError, createApiClient } from '@/lib/api-client';
import { publicEnv } from '@/lib/env';

const get = createApiClient(publicEnv.apiBaseUrl);
const healthSchema = z.object({ status: z.literal('ok') });
const readySchema = z.object({ status: z.literal('ready') });
// Leave room for the backend's cloud readiness budget and connection cleanup.
const readinessTimeoutMs = 25_000;

export async function getBackendStatus(signal?: AbortSignal): Promise<'ready' | 'degraded'> {
  const [, readiness] = await Promise.all([
    get('health', healthSchema, signal),
    get('ready', readySchema, signal, readinessTimeoutMs).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 503) return 'degraded' as const;
      throw error;
    }),
  ]);
  return readiness === 'degraded' ? readiness : 'ready';
}
