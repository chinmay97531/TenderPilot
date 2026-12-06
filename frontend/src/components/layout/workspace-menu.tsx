'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import { accountRequest } from '@/features/account/client';
import type { UserAccount } from '@/features/account/types';

export function WorkspaceMenu() {
  const path = usePathname();
  const [user, setUser] = useState<UserAccount | null>(null);
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let active = true;
    void accountRequest<UserAccount>('auth/me', 'GET', undefined, false)
      .then(async (account) => {
        if (!active) return;
        setUser(account);
        const count = await accountRequest<{ unread: number }>('notifications/unread-count');
        if (active) setUnread(count.unread);
      })
      .catch(() => {
        if (active) setUser(null);
      });
    return () => {
      active = false;
    };
  }, [path]);

  if (!user)
    return (
      <Link className="control" href="/sign-in">
        Sign in
      </Link>
    );
  return (
    <details className="relative">
      <summary className="control max-w-48 cursor-pointer truncate">
        {user.full_name}
        {unread > 0 && <span aria-label={unread + ' unread notifications'}> · {unread}</span>}
      </summary>
      <nav
        aria-label="Account menu"
        className="glass-elevated absolute right-0 mt-2 grid min-w-44 gap-1 p-2 shadow-lg"
      >
        <Link className="control" href="/account/dashboard">
          Workspace
        </Link>
        <Link className="control" href="/account/notifications">
          Notifications
        </Link>
        <Link className="control" href="/account/settings">
          Account settings
        </Link>
        {user.role === 'admin' && (
          <Link className="control" href="/admin/ingestion">
            Ingestion operations
          </Link>
        )}
      </nav>
    </details>
  );
}
