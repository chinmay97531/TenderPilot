export class AccountError extends Error {
  constructor(readonly status: number) {
    super(
      {
        400: 'This code is invalid or has expired.',
        401: 'Sign in with a valid email and password to continue.',
        403: 'This request could not be authorized. Reload the page and try again.',
        404: 'This record is unavailable.',
        409: 'Your data or the tender changed. Reload before continuing.',
        422: 'Check the field values, including the required fields and dates.',
        429: 'Too many attempts. Wait a minute before retrying.',
        503: 'Account services are temporarily unavailable.',
      }[status] ?? 'The request failed. Please try again.',
    );
  }
}

const base = '/api/workspace/';
let activeRefresh: Promise<boolean> | null = null;
async function refreshSession() {
  if (activeRefresh) return activeRefresh;
  async function rotate() {
    const current = await fetch(base + 'auth/me', { cache: 'no-store' });
    if (current.ok) return true;
    return (await fetch(base + 'auth/refresh', { method: 'POST', cache: 'no-store' })).ok;
  }
  const serialized = async () =>
    navigator.locks ? await navigator.locks.request('tenderpilot-refresh', rotate) : await rotate();
  activeRefresh = serialized()
    .catch(() => false)
    .finally(() => {
      activeRefresh = null;
    });
  return activeRefresh;
}

export async function accountRequest<T>(
  path: string,
  method = 'GET',
  data?: object,
  refresh = true,
): Promise<T> {
  const init: RequestInit = { method, cache: 'no-store' };
  if (data !== undefined) {
    init.headers = { 'Content-Type': 'application/json' };
    init.body = JSON.stringify(data);
  }
  let response = await fetch(base + path, init);
  if (response.status === 401 && refresh && (await refreshSession())) {
    response = await fetch(base + path, init);
  }
  if (!response.ok) throw new AccountError(response.status);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function safeReturn(value: string | string[] | undefined) {
  return typeof value === 'string' &&
    (value === '/assistant' ||
      /^\/assistant\?tender=[a-f0-9-]{36}$/i.test(value) ||
      /^\/tenders\/[a-f0-9-]{36}(?:\/eligibility|\/preparation(?:\/eligibility)?)?$/i.test(value) ||
      /^\/development\/tenders\/[a-f0-9-]{36}\/(?:assistant|eligibility|preparation)$/i.test(value))
    ? value
    : '/account/dashboard';
}
