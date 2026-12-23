'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  Building2,
  Settings,
  SunMoon,
  UserRound,
  LogOut,
  ChevronDown,
  X,
  CircleHelp,
} from 'lucide-react';
import { accountRequest } from './client';
import { accountInitials, UserAvatar } from './avatar';
import { NotificationCenter } from './alerts-center';
import type { ProfileView, UserAccount } from './types';
import { Button } from '@/components/ui/button';

export function useExit() {
  const cache = useQueryClient();
  return () => {
    cache.clear();
    window.location.replace('/sign-in');
  };
}
export function HeaderMenus({ user, unread }: { user: UserAccount; unread: number }) {
  const [open, setOpen] = useState('');
  const [error, setError] = useState(false);
  const [working, setWorking] = useState(false);

  const dialog = useRef<HTMLDialogElement>(null);
  const exit = useExit();
  const name = useQuery({
    queryKey: ['company', user.id],
    enabled: open === 'account',
    retry: false,
    gcTime: 0,
    queryFn: async () => (await accountRequest<ProfileView>('business-profile')).data.business.name,
  });
  useEffect(() => {
    const el = dialog.current;
    if (!open || !el) return;
    el.showModal();
    return () => el.close();
  }, [open]);
  async function logout() {
    setWorking(true);
    setError(false);
    try {
      await accountRequest('auth/logout', 'POST');
      setOpen('');
      exit();
    } catch {
      setError(true);
      setWorking(false);
    }
  }
  return (
    <div className="flex items-center gap-2">
      <button
        className="workspace-icon"
        title="Notifications"
        aria-haspopup="dialog"
        aria-expanded={open === 'bell'}
        aria-label={'Notifications, ' + unread + ' unread'}
        onClick={() => setOpen('bell')}
      >
        <Bell size={19} />
        {unread > 0 && <span className="workspace-unread-dot" />}
      </button>
      <button
        className="workspace-profile"
        aria-label={accountInitials(user.full_name) + ' · Account menu for ' + user.full_name}
        aria-haspopup="dialog"
        aria-expanded={open === 'account'}
        onClick={() => setOpen('account')}
      >
        <UserAvatar userId={user.id} name={user.full_name} />
        <ChevronDown size={14} />
      </button>
      {open && (
        <dialog
          ref={dialog}
          className="header-sheet pane reveal"
          aria-label={open === 'bell' ? 'Notifications' : 'My account'}
          onCancel={() => setOpen('')}
          onClick={(e) => {
            const b = e.currentTarget.getBoundingClientRect();
            if (
              (e.target === e.currentTarget &&
                (e.clientX < b.left ||
                  e.clientX > b.right ||
                  e.clientY < b.top ||
                  e.clientY > b.bottom)) ||
              (e.target instanceof Element && e.target.closest('a'))
            )
              setOpen('');
          }}
          onKeyDown={(e) => {
            if (!['ArrowUp', 'ArrowDown'].includes(e.key) || e.target instanceof HTMLSelectElement)
              return;
            const items = [...e.currentTarget.querySelectorAll<HTMLElement>('a,button:enabled')];
            e.preventDefault();
            items[
              (items.indexOf(e.target as HTMLElement) +
                items.length +
                (e.key === 'ArrowDown' ? 1 : -1)) %
                items.length
            ]?.focus();
          }}
        >
          <div className="pane-head">
            <h2 className="mr-auto">
              {open === 'bell' ? 'Notifications · ' + unread + ' unread' : 'My account'}
            </h2>
            <Button
              iconOnly
              title="Close"
              aria-label="Close panel"
              leadingIcon={X}
              onClick={() => setOpen('')}
            />
          </div>
          {open === 'bell' ? (
            <NotificationCenter compact />
          ) : (
            <>
              <div className="flex items-center gap-3 mb-4">
                <UserAvatar userId={user.id} name={user.full_name} size="medium" />
                <div className="min-w-0">
                  <strong>{user.full_name}</strong>
                  <p>{user.email}</p>
                  <small>{name.data}</small>
                </div>
              </div>
              {(
                [
                  [UserRound, 'My account', '/account/settings?tab=account'],
                  [Building2, 'Business profile', '/account/onboarding'],
                  [Settings, 'Settings', '/account/settings'],
                  [SunMoon, 'Appearance', '/account/settings?tab=appearance'],
                  [CircleHelp, 'Guided tour', '/judge'],
                ] as const
              ).map(([Icon, title, href]) => (
                <Link className="workspace-nav-link" key={title} href={href}>
                  <Icon size={17} />
                  {title}
                </Link>
              ))}
              <Button
                className="w-full mt-2"
                leadingIcon={LogOut}
                loading={working}
                onClick={() => void logout()}
              >
                Sign out
              </Button>
              {error && <p role="alert">Sign-out could not be confirmed. Please retry.</p>}
            </>
          )}
        </dialog>
      )}
    </div>
  );
}
