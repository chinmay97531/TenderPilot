'use client';

import Image from 'next/image';
import { Pencil } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { createContext, useRef, useState } from 'react';
import { cn } from '@/lib/utils';
import { accountRequest } from './client';
import type { UserAccount } from './types';

export const WorkspaceUser = createContext<UserAccount | null>(null);

export type AvatarView = {
  user_id: string;
  source: 'google' | 'custom' | null;
  url: string | null;
  expires_at: string | null;
  image_version?: string | null;
  google_linked: boolean;
  storage_available: boolean;
};

export const avatarKey = (userId: string) => ['account-avatar', userId] as const;

export function useAvatar(userId: string) {
  return useQuery({
    queryKey: avatarKey(userId),
    queryFn: async () => {
      const result = await accountRequest<AvatarView>('account/avatar');
      if (result.user_id !== userId) throw new Error('The active account changed.');
      return result;
    },
    staleTime: 60_000,
    retry: false,
  });
}

const sizes = { small: 36, medium: 48, large: 78 };

export function accountInitials(name: string) {
  return (
    name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => Array.from(part)[0] ?? '')
      .join('')
      .toUpperCase() || 'TP'
  );
}

export function UserAvatar({
  userId,
  name,
  size = 'small',
  onEdit,
}: {
  userId: string;
  name: string;
  size?: keyof typeof sizes;
  onEdit?: () => void;
}) {
  const query = useAvatar(userId);
  const [failed, setFailed] = useState('');
  const retried = useRef(false);
  const version = query.data?.image_version;
  const url = version
    ? '/api/workspace/account/avatar/image?version=' + encodeURIComponent(version)
    : query.data?.url;
  const initials = accountInitials(name);
  const dimension = sizes[size];
  return (
    <span className="user-avatar-wrap">
      <span
        className={cn('user-avatar', query.isPending && 'user-avatar-loading')}
        role="img"
        aria-label={`${name || 'Account'} profile picture`}
        aria-busy={query.isPending}
        title={url && url === failed ? 'Profile picture is temporarily unavailable' : undefined}
        style={{ width: dimension, height: dimension }}
      >
        <span aria-hidden="true">{initials}</span>
        {url && failed !== url && (
          <Image
            className="user-avatar-image"
            src={url}
            width={dimension}
            height={dimension}
            alt=""
            referrerPolicy="no-referrer"
            unoptimized
            onLoad={() => {
              retried.current = false;
            }}
            onError={() => {
              setFailed(url);
              if (!retried.current) {
                retried.current = true;
                void query.refetch({ cancelRefetch: false }).then((result) => {
                  if (version && result.isSuccess)
                    setFailed((current) => (current === url ? '' : current));
                });
              }
            }}
          />
        )}
      </span>
      {onEdit && (
        <button
          type="button"
          className="user-avatar-edit"
          aria-label="Edit profile picture"
          title="Edit profile picture"
          onClick={onEdit}
        >
          <Pencil size={13} aria-hidden="true" />
        </button>
      )}
    </span>
  );
}
