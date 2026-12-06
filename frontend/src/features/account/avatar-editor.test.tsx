import { describe, expect, it } from 'vitest';
import { avatarCrop, googleAvatarError } from './avatar-editor';

describe('avatar crop', () => {
  it('centers the largest square by default', () => {
    expect(avatarCrop(400, 300, { zoom: 1, x: 50, y: 50 })).toEqual({
      size: 300,
      left: 50,
      top: 0,
    });
  });
  it('keeps a zoomed crop inside the original image at both position extremes', () => {
    expect(avatarCrop(300, 400, { zoom: 2, x: 0, y: 100 })).toEqual({
      size: 150,
      left: 0,
      top: 250,
    });
  });
});

describe('Google avatar restore messages', () => {
  it('distinguishes missing photos from storage failures', () => {
    expect(googleAvatarError('no-photo')).toContain('Google did not share');
    expect(googleAvatarError('storage-failed')).toContain('could not save');
    expect(googleAvatarError('authorization-failed')).toContain('linked Google account');
    expect(googleAvatarError('unknown')).toBe('');
  });
});
