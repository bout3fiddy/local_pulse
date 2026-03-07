import { createEffect, createMemo, createSignal } from 'solid-js';
import type { Accessor } from 'solid-js';
import { getAccessToken } from '@/stores/auth';
import { showError, showSuccess } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { deleteUserPoster, type UserPoster } from '@/lib/api/events';
import {
  clearPosterDeleted,
  getDeletedPosterIds,
  markPosterDeleted,
} from '@/lib/cache/optimisticActions';
import { clearEventListCache } from '@/lib/cache/eventListCache';
import { invalidateEventDetailsByEntity } from '@/lib/cache/eventDetails';
import { dispatchPosterDeleted, dispatchPosterPublished } from '@/utils/posterEvents';

interface PublishedPostersStateOptions {
  open: () => boolean;
  user: () => { email?: string | null; id?: string | null } | null;
  publishedPosters: Accessor<UserPoster[]>;
  publishedLoading: Accessor<boolean>;
  refetchPublishedPosters: () => void;
}

export function usePublishedPostersState(options: PublishedPostersStateOptions) {
  const [optimisticDeletedPosters, setOptimisticDeletedPosters] = createSignal<string[]>([]);
  let knownPublishedPosterIds: Set<string> | null = null;

  createEffect(() => {
    const userData = options.user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!options.open() || !userKey) {
      setOptimisticDeletedPosters([]);
      return;
    }
    setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
  });

  const visiblePublishedPosters = createMemo(() => {
    const posters = options.publishedPosters() ?? [];
    const deleted = new Set(optimisticDeletedPosters());
    if (deleted.size === 0) {
      return posters.filter((poster) => poster.published === true);
    }
    return posters
      .filter((poster) => poster.published === true)
      .filter((poster) => !deleted.has(poster.poster_id));
  });

  createEffect(() => {
    if (!options.open()) {
      knownPublishedPosterIds = null;
      return;
    }

    if (options.publishedLoading()) {
      return;
    }

    const currentIds = new Set(visiblePublishedPosters().map((poster) => poster.poster_id));
    const previousIds = knownPublishedPosterIds;

    if (previousIds) {
      currentIds.forEach((posterId) => {
        if (!previousIds.has(posterId)) {
          dispatchPosterPublished(posterId);
        }
      });
    }

    knownPublishedPosterIds = currentIds;
  });

  const handleDeletePublished = async (posterId: string) => {
    const token = getAccessToken();
    const userData = options.user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!token || !userKey) {
      showError('Please sign in to manage posters');
      return;
    }

    try {
      setOptimisticDeletedPosters((prev) => (prev.includes(posterId) ? prev : [...prev, posterId]));
      markPosterDeleted(userKey, posterId);
      await deleteUserPoster(posterId, token);
      invalidateEventDetailsByEntity('poster', posterId);
      clearEventListCache();
      await options.refetchPublishedPosters();
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
      showSuccess('Poster deleted');
      dispatchPosterDeleted(posterId);
    } catch (err) {
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters((prev) => prev.filter((id) => id !== posterId));
      showErrorWithFallback(err, 'Failed to delete poster', showError);
    }
  };

  const resetOptimisticDeletedPosters = () => {
    setOptimisticDeletedPosters([]);
  };

  return {
    optimisticDeletedPosters,
    visiblePublishedPosters,
    handleDeletePublished,
    resetOptimisticDeletedPosters,
  };
}
