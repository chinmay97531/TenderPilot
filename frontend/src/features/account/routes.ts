const id = '[a-f0-9-]{36}';
const protectedTender = new RegExp(
  '^/tenders/' +
    id +
    '/(?:eligibility|preparation(?:/eligibility)?|documents/' +
    id +
    '/' +
    id +
    ')$',
  'i',
);
const developmentTender = new RegExp(
  '^/development/tenders/' + id + '/(?:assistant|eligibility|preparation)$',
  'i',
);
const account =
  /^\/account(?:\/(?:dashboard|recommendations|deadlines|saved-tenders|eligibility|bid-preparation|notifications|searches|settings|onboarding))?$/;
const adminIngestion = /^\/admin\/ingestion$/;
export const dashboard = '/account/dashboard';

export const authPaths = {
  login: '/sign-in',
  register: '/sign-up',
  forgot: '/forgot-password',
  reset: '/reset-password',
  verify: '/verify-email',
} as const;

export function protectedPath(path: string) {
  return (
    path === '/assistant' ||
    account.test(path) ||
    adminIngestion.test(path) ||
    protectedTender.test(path)
  );
}

export function safeReturn(value: string | string[] | undefined) {
  if (typeof value !== 'string' || value.length > 256) return dashboard;
  const [path, query] = value.split('?');
  if (value.includes('#')) return dashboard;
  if (value === path) {
    if (
      protectedPath(path) ||
      developmentTender.test(path) ||
      new RegExp('^/tenders/' + id + '$', 'i').test(path)
    )
      return path === '/account' ? dashboard : path;
  } else if (
    value === path + '?' + query &&
    ((/^\/account\/(eligibility|bid-preparation)$/.test(path) &&
      new RegExp('^tender=' + id + '$', 'i').test(query)) ||
      (path === '/account/settings' &&
        /^tab=(account|appearance|notifications|security|privacy|preferences)$/.test(query)) ||
      (path === '/assistant' && new RegExp('^tender=' + id + '$', 'i').test(query)) ||
      (protectedTender.test(path) &&
        ((path.includes('/documents/') && /^page=[1-9][0-9]{0,3}$/.test(query)) ||
          (path.endsWith('/preparation') && new RegExp('^report=' + id + '$', 'i').test(query)) ||
          (path.endsWith('/eligibility') &&
            new RegExp('^assessment=' + id + '$', 'i').test(query)))))
  ) {
    return value;
  }
  // Preserve the requested private screen even when transient filters cannot be forwarded.
  if (account.test(path) && path !== '/account') return path;
  return dashboard;
}

export function signInPath(next: string = dashboard) {
  return '/sign-in?next=' + encodeURIComponent(safeReturn(next));
}

export function onboardingPath(next: string) {
  return '/account/onboarding?next=' + encodeURIComponent(safeReturn(next));
}
