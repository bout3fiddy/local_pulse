import { batch, createMemo, createSignal, type Accessor } from 'solid-js';
import type { UserProfile } from '@/types/auth';

interface SessionLikesState {
  likedPosterIds: Accessor<Set<string>>;
  applySessionLike: (posterId: string) => void;
  applySessionUnlike: (posterId: string) => void;
  resetSessionLikes: () => void;
}

export function useSessionLikes(
  profile: Accessor<UserProfile | null>
): SessionLikesState {
  const [sessionLikedIds, setSessionLikedIds] = createSignal<Set<string>>(new Set());
  const [sessionUnlikedIds, setSessionUnlikedIds] = createSignal<Set<string>>(new Set());

  const likedPosterIds = createMemo(() => {
    const profileLikes = new Set(profile()?.likes?.map((like) => like.poster_id) ?? []);
    const sessionLikes = sessionLikedIds();
    const sessionUnlikes = sessionUnlikedIds();

    const result = new Set(profileLikes);
    sessionLikes.forEach((id) => result.add(id));
    sessionUnlikes.forEach((id) => result.delete(id));
    return result;
  });

  const applySessionLike = (posterId: string): void => {
    batch(() => {
      setSessionLikedIds((prev) => new Set([...prev, posterId]));
      setSessionUnlikedIds((prev) => {
        const next = new Set(prev);
        next.delete(posterId);
        return next;
      });
    });
  };

  const applySessionUnlike = (posterId: string): void => {
    batch(() => {
      setSessionUnlikedIds((prev) => new Set([...prev, posterId]));
      setSessionLikedIds((prev) => {
        const next = new Set(prev);
        next.delete(posterId);
        return next;
      });
    });
  };

  const resetSessionLikes = (): void => {
    setSessionLikedIds(new Set<string>());
    setSessionUnlikedIds(new Set<string>());
  };

  return {
    likedPosterIds,
    applySessionLike,
    applySessionUnlike,
    resetSessionLikes,
  };
}
