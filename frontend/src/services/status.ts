import { z } from 'zod';
import { ApiError, createApiClient } from '@/lib/api-client';
import { publicEnv } from '@/lib/env';

const get = createApiClient(publicEnv.apiBaseUrl);
const readySchema = z.object({ status: z.literal('ready') });

export async function getBackendStatus(signal?: AbortSignal): Promise<'ready' | 'degraded'> {
  try {
    await get('ready', readySchema, signal);
    return 'ready';
  } catch (error) {
    if (error instanceof ApiError && error.status === 503) return 'degraded';
    throw error;
  }
}
