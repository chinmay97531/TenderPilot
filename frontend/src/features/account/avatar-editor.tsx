'use client';

import { LoadingState } from '@/components/ui/loading-state';
import { useQueryClient } from '@tanstack/react-query';
import { Camera, Check, Link2, Trash2, Upload, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { PanelHeading } from '@/components/ui/workspace';
import { AccountError, accountRequest } from './client';
import { avatarKey, type AvatarView, useAvatar, UserAvatar } from './avatar';
import type { UserAccount } from './types';

const edge = 512;
const fileLimit = 5 * 1024 * 1024;
const accepted = 'image/jpeg,image/png,image/webp';
const initialCrop = { zoom: 1, x: 50, y: 50 };

async function readImage(file: File) {
  if (file.size > fileLimit) throw new Error('Choose a picture no larger than 5 MB.');
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  const jpeg = header[0] === 255 && header[1] === 216 && header[2] === 255;
  const png = header[0] === 137 && String.fromCharCode(...header.slice(1, 4)) === 'PNG';
  const webp =
    String.fromCharCode(...header.slice(0, 4)) === 'RIFF' &&
    String.fromCharCode(...header.slice(8, 12)) === 'WEBP';
  if (!jpeg && !png && !webp) throw new Error('Choose a JPEG, PNG or WebP image.');
  const image = await createImageBitmap(file).catch(() => {
    throw new Error('This image could not be decoded.');
  });
  if (image.width > 4096 || image.height > 4096) {
    image.close();
    throw new Error('Choose a picture no larger than 4096 × 4096 pixels.');
  }
  return image;
}

export function avatarCrop(width: number, height: number, crop: typeof initialCrop) {
  const size = Math.min(width, height) / crop.zoom;
  return { size, left: ((width - size) * crop.x) / 100, top: ((height - size) * crop.y) / 100 };
}

const restoreErrors: Record<string, string> = {
  failed: 'Your Google picture could not be restored. Try again or upload a picture.',
  'authorization-failed':
    'Google authorization was incomplete or used a different account. Try again with your linked Google account.',
  'no-photo':
    'Google did not share a profile picture. Add one to your Google account or upload an image here.',
  'profile-failed':
    'TenderPilot could not read your Google profile. Try again or upload a picture.',
  'download-failed':
    'TenderPilot could not download or read your Google picture. Try again or upload an image here.',
  'storage-failed': 'TenderPilot could not save your picture. Try again later.',
};

export function googleAvatarError(result?: string) {
  return result && Object.hasOwn(restoreErrors, result) ? restoreErrors[result] : '';
}

export function AvatarEditor({ user, googleResult }: { user: UserAccount; googleResult?: string }) {
  const cache = useQueryClient();
  const avatar = useAvatar(user.id);
  const input = useRef<HTMLInputElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const selection = useRef(0);
  const [image, setImage] = useState<ImageBitmap>();
  const [crop, setCrop] = useState(initialCrop);
  const [pending, setPending] = useState(false);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState(() => googleAvatarError(googleResult));
  const [notice, setNotice] = useState(
    googleResult === 'restored' ? 'Google profile picture restored.' : '',
  );

  useEffect(() => () => image?.close(), [image]);
  useEffect(
    () => () => {
      selection.current += 1;
    },
    [],
  );

  useEffect(() => {
    const context = canvas.current?.getContext('2d');
    if (!image || !context) return;
    const { size, left, top } = avatarCrop(image.width, image.height, crop);
    context.clearRect(0, 0, edge, edge);
    context.drawImage(image, left, top, size, size, 0, 0, edge, edge);
  }, [image, crop]);

  async function choose(file: File | undefined) {
    if (!file || pending || !avatar.data?.storage_available) return;
    const version = ++selection.current;
    setError('');
    setNotice('');
    setReading(true);
    setImage(undefined);
    try {
      const next = await readImage(file);
      if (version !== selection.current) {
        next.close();
        return;
      }
      setCrop(initialCrop);
      setImage(next);
    } catch (cause) {
      if (version === selection.current)
        setError(cause instanceof Error ? cause.message : 'The image could not be opened.');
    } finally {
      if (version === selection.current) setReading(false);
    }
  }

  async function persist(action: 'save' | 'remove' | 'restore') {
    setPending(true);
    setError('');
    setNotice('');
    try {
      if (action === 'restore') {
        const result = await accountRequest<{ authorization_url: string }>(
          'account/avatar/restore-google',
          'POST',
        );
        if (!result.authorization_url.startsWith('https://accounts.google.com/o/oauth2/v2/auth?'))
          throw new Error('Google sign-in is unavailable.');
        window.location.assign(result.authorization_url);
        return;
      }
      let data: Blob | undefined;
      if (action === 'save') {
        const preview = canvas.current;
        if (!preview) throw new Error('The image preview is unavailable.');
        data = await new Promise<Blob | undefined>((resolve) => {
          preview.toBlob((blob) => resolve(blob ?? undefined), 'image/webp', 0.86);
        });
        if (!data || data.type !== 'image/webp')
          throw new Error('The cropped image could not be prepared.');
      }
      const updated = await accountRequest<AvatarView>(
        'account/avatar',
        action === 'save' ? 'PUT' : 'DELETE',
        data,
      );
      if (updated.user_id !== user.id) throw new Error('The active account changed.');
      await cache.cancelQueries({ queryKey: avatarKey(user.id) });
      cache.setQueryData(avatarKey(user.id), updated);
      setImage(undefined);
      setNotice(action === 'save' ? 'Profile picture saved.' : 'Profile picture removed.');
    } catch (cause) {
      setError(
        cause instanceof AccountError && cause.status === 422
          ? 'The image is invalid or exceeds the supported dimensions.'
          : cause instanceof Error
            ? cause.message
            : 'The profile picture could not be updated.',
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="glass workspace-panel" aria-labelledby="profile-picture-heading">
      <div id="profile-picture-heading">
        <PanelHeading title="Profile picture" icon={Camera} />
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <UserAvatar
          userId={user.id}
          name={user.full_name}
          size="large"
          onEdit={
            avatar.data?.storage_available && !pending ? () => input.current?.click() : undefined
          }
        />
        <div className="min-w-0">
          <p className="font-semibold">{user.full_name}</p>
          <p className="text-sm text-muted-foreground">
            {avatar.data?.source === 'google'
              ? 'Google profile picture'
              : avatar.data?.source === 'custom'
                ? 'Custom profile picture'
                : 'Initials'}
          </p>
        </div>
      </div>
      <input
        ref={input}
        aria-label="Choose profile picture"
        className="hidden"
        type="file"
        accept={accepted}
        onChange={(event) => {
          void choose(event.target.files?.[0]);
          event.target.value = '';
        }}
      />
      {avatar.data?.storage_available ? (
        <div
          className="avatar-drop"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            void choose(event.dataTransfer.files[0]);
          }}
        >
          <Button
            variant="glass"
            leadingIcon={Upload}
            disabled={pending}
            onClick={() => input.current?.click()}
          >
            Upload image
          </Button>
          <p className="text-sm text-muted-foreground">
            Drop a JPEG, PNG or WebP here. Up to 5 MB and 4096 × 4096 pixels.
          </p>
        </div>
      ) : avatar.isPending ? (
        <LoadingState layout="summary" label="Checking picture settings…" />
      ) : (
        <p className="text-sm text-muted-foreground">Profile picture uploads are unavailable.</p>
      )}
      {image && (
        <div className="avatar-crop">
          <canvas
            aria-label="Cropped profile picture preview"
            role="img"
            ref={canvas}
            height={edge}
            width={edge}
          />
          <div className="grid min-w-0 gap-2">
            {(
              [
                { key: 'zoom', label: 'Zoom', min: 1, max: 3, step: 0.05 },
                { key: 'x', label: 'Horizontal position', min: 0, max: 100, step: 1 },
                { key: 'y', label: 'Vertical position', min: 0, max: 100, step: 1 },
              ] as const
            ).map(({ key, label, min, max, step }) => (
              <label className="grid gap-1 text-sm" key={key}>
                {label}
                <input
                  type="range"
                  min={min}
                  max={max}
                  step={step}
                  value={crop[key]}
                  disabled={pending}
                  onChange={(event) => setCrop({ ...crop, [key]: Number(event.target.value) })}
                />
              </label>
            ))}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                leadingIcon={Check}
                loading={pending}
                onClick={() => void persist('save')}
              >
                Save picture
              </Button>
              <Button
                variant="ghost"
                leadingIcon={X}
                disabled={pending}
                onClick={() => setImage(undefined)}
              >
                Cancel
              </Button>
            </div>
          </div>
        </div>
      )}
      {!image && (
        <div className="flex flex-wrap gap-2">
          {avatar.data?.source && (
            <Button
              variant="ghost"
              leadingIcon={Trash2}
              disabled={pending}
              onClick={() => void persist('remove')}
            >
              Remove picture
            </Button>
          )}
          {avatar.data?.google_linked && avatar.data.storage_available && (
            <Button
              variant="glass"
              leadingIcon={Link2}
              disabled={pending}
              onClick={() => void persist('restore')}
            >
              Restore Google picture
            </Button>
          )}
        </div>
      )}
      {(reading || notice) && <p role="status">{reading ? 'Preparing image preview…' : notice}</p>}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}
