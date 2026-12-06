import { NextRequest, NextResponse } from 'next/server';
import { demoDisabled, protectedCatalogAccess } from '@/lib/development-auth';
import { protectedPath, signInPath } from '@/features/account/routes';

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!pathname.startsWith('/development')) {
    if (
      demoDisabled() &&
      protectedPath(pathname) &&
      !request.cookies.has('tp_access') &&
      !request.cookies.has('tp_refresh')
    ) {
      const response = NextResponse.redirect(new URL(signInPath(pathname + search), request.url));
      response.headers.set('Cache-Control', 'private, no-store');
      return response;
    }
    return NextResponse.next();
  }
  const status = protectedCatalogAccess(request.headers);
  const response =
    status === 200
      ? NextResponse.next()
      : new NextResponse(
          status === 401 ? 'Local development credentials required.' : 'Not available.',
          { status },
        );
  if (status === 401) response.headers.set('WWW-Authenticate', 'Basic realm="TenderPilot local"');
  response.headers.set('Cache-Control', 'private, no-store');
  response.headers.set('Referrer-Policy', 'no-referrer');
  response.headers.set('X-Robots-Tag', 'noindex, nofollow');
  response.headers.set('X-Frame-Options', 'DENY');
  return response;
}

export const config = {
  matcher: [
    '/development/:path*',
    '/account/:path*',
    '/admin/:path*',
    '/assistant',
    '/tenders/:path*',
  ],
};
