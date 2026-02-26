import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it } from 'vitest';
import type { UserProfile } from '@/types/auth';
import { useSessionLikes } from './useSessionLikes';

function buildProfile(posterIds: string[]): UserProfile {
  return {
    id: 'user-1',
    email: 'user@example.com',
    display_name: 'User',
    avatar_url: null,
    cities: [],
    likes_count: posterIds.length,
    likes: posterIds.map((posterId) => ({
      poster_id: posterId,
      title: null,
      event_datetime: null,
      location: null,
      liked_at: '2026-02-23T00:00:00.000Z',
    })),
  };
}

describe('useSessionLikes', () => {
  it('merges profile likes with session like/unlike mutations', () => {
    createRoot((dispose) => {
      const [profile] = createSignal<UserProfile | null>(buildProfile(['poster-1', 'poster-2']));
      const sessionLikes = useSessionLikes(profile);

      expect([...sessionLikes.likedPosterIds()].sort()).toEqual(['poster-1', 'poster-2']);

      sessionLikes.applySessionUnlike('poster-1');
      expect([...sessionLikes.likedPosterIds()].sort()).toEqual(['poster-2']);

      sessionLikes.applySessionLike('poster-3');
      expect([...sessionLikes.likedPosterIds()].sort()).toEqual(['poster-2', 'poster-3']);

      sessionLikes.applySessionLike('poster-1');
      expect([...sessionLikes.likedPosterIds()].sort()).toEqual([
        'poster-1',
        'poster-2',
        'poster-3',
      ]);

      dispose();
    });
  });

  it('resets session mutations and follows profile updates reactively', () => {
    createRoot((dispose) => {
      const [profile, setProfile] = createSignal<UserProfile | null>(buildProfile(['poster-1']));
      const sessionLikes = useSessionLikes(profile);

      sessionLikes.applySessionLike('poster-2');
      expect([...sessionLikes.likedPosterIds()].sort()).toEqual(['poster-1', 'poster-2']);

      sessionLikes.resetSessionLikes();
      expect([...sessionLikes.likedPosterIds()]).toEqual(['poster-1']);

      setProfile(buildProfile(['poster-4']));
      expect([...sessionLikes.likedPosterIds()]).toEqual(['poster-4']);

      dispose();
    });
  });
});
