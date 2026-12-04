import type { ZodType } from 'zod';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null = null,
    readonly requestId: string | null = null,
    readonly kind: 'http' | 'timeout' | 'network' | 'invalid-response' = 'http',
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function createApiClient(baseUrl: string, bearer?: string) {
  return async function get<T>(
    path: string,
    schema: ZodType<T>,
    signal?: AbortSignal,
    timeoutMs = 5000,
  ): Promise<T> {
    const requestTimeout = AbortSignal.timeout(timeoutMs);
    const requestSignal = signal ? AbortSignal.any([signal, requestTimeout]) : requestTimeout;

    let status: number | null = null;
    let requestId: string | null = null;
    try {
      const response = await fetch(new URL(path, baseUrl + '/'), {
        headers: bearer
          ? { Accept: 'application/json', Authorization: 'Bearer ' + bearer }
          : { Accept: 'application/json' },
        redirect: 'error',
        credentials: 'omit',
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
        throw new ApiError(
          'The API returned an invalid response.',
          status,
          requestId,
          'invalid-response',
        );
      }
      return result.data;
    } catch (error) {
      if (signal?.aborted || error instanceof ApiError) throw error;

      const message = requestTimeout.aborted
        ? 'The API request timed out.'
        : status === null
          ? 'Could not reach the API.'
          : 'The API returned an invalid response.';
      const kind = requestTimeout.aborted
        ? 'timeout'
        : status === null
          ? 'network'
          : 'invalid-response';
      throw new ApiError(message, status, requestId, kind);
    }
  };
}

export function apiFailure(error: unknown, fallback: string) {
  if (!(error instanceof ApiError)) return fallback;
  if (error.kind === 'timeout') return 'The backend took too long to respond. Try again.';
  if (error.kind === 'invalid-response') return 'The backend returned an unexpected response.';
  if (error.status === 401) return 'Sign-in is required to access this information.';
  if (error.status === 403) return 'You do not have permission to access this information.';
  if (error.status === 400 || error.status === 422)
    return 'Check the filter values and make sure each range starts before it ends.';
  return fallback;
}
