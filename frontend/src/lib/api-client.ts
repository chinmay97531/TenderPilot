import type { ZodType } from 'zod';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null = null,
    readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function createApiClient(baseUrl: string) {
  return async function get<T>(path: string, schema: ZodType<T>, signal?: AbortSignal): Promise<T> {
    const requestTimeout = AbortSignal.timeout(5000);
    const requestSignal = signal ? AbortSignal.any([signal, requestTimeout]) : requestTimeout;

    let status: number | null = null;
    let requestId: string | null = null;
    try {
      const response = await fetch(new URL(path, baseUrl + '/'), {
        headers: { Accept: 'application/json' },
        cache: 'no-store',
        signal: requestSignal,
      });
      status = response.status;
      requestId = response.headers.get('X-Request-ID');

      if (!response.ok) {
        throw new ApiError('The API returned an error.', status, requestId);
      }

      const result = schema.safeParse(await response.json());
      if (!result.success) {
        throw new ApiError('The API returned an invalid response.', status, requestId);
      }
      return result.data;
    } catch (error) {
      if (signal?.aborted || error instanceof ApiError) throw error;

      const message = requestTimeout.aborted
        ? 'The API request timed out.'
        : status === null
          ? 'Could not reach the API.'
          : 'The API returned an invalid response.';
      throw new ApiError(message, status, requestId);
    }
  };
}
