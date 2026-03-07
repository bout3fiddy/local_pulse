import { createEffect } from 'solid-js';
import type { Accessor } from 'solid-js';
import { consumeLikeIntent } from '@/utils/authIntent';
import { toggleLike } from '@/lib/api/likes';
import { setLikeState } from '@/stores/likes';
import { getAccessToken } from '@/stores/auth';
import { submitLikeTelemetry } from '@/lib/telemetry';
import { dispatchPosterLiked } from '@/utils/posterEvents';

/**
 * Shared owner for post-auth like-intent consumption.
 *
 * Must be mounted once at the app level (e.g. in Layout).
 * When authentication completes, reads the pending like intent from storage
 * and performs the like via API + store update. This avoids the race where
 * multiple mounted LikeButton instances compete to consume the same intent.
 */
export function useLikeIntentConsumer(user: Accessor<unknown | null>): void {
  createEffect(() => {
    if (!user()) return;
    const pendingPosterId = consumeLikeIntent();
    if (!pendingPosterId) return;

    const token = getAccessToken();
    if (!token) return;

    void (async () => {
      try {
        const response = await toggleLike(pendingPosterId, token);
        setLikeState(pendingPosterId, response);
        if (response.liked) {
          void submitLikeTelemetry(pendingPosterId);
          dispatchPosterLiked(pendingPosterId);
        }
      } catch {
        // Intent consumption failed — the like is lost but the user can retry manually.
      }
    })();
  });
}
