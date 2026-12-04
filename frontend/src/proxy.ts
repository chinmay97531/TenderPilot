import { NextRequest, NextResponse } from 'next/server';
import { checkDevelopmentAccess, localCatalogToken } from '@/lib/development-auth';

export function proxy(request: NextRequest) {
  const status = checkDevelopmentAccess(request.headers, localCatalogToken());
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

export const config = { matcher: '/development/:path*' };
