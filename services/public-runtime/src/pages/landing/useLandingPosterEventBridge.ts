import { createEffect, onMount, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { onPosterDeleted, onPosterLiked, onPosterPublished, onPosterUnliked } from '@/utils/posterEvents';

export function useLandingPosterEventBridge(options: {
  showUploadModal: Accessor<boolean>;
  refetch: () => void;
  onPosterLike: (posterId: string) => void;
  onPosterUnlike: (posterId: string) => void;
}): void {
  let pendingRefetch = false;

  const refetchWhenUploadModalClosed = (): void => {
    if (options.showUploadModal()) {
      pendingRefetch = true;
      return;
    }
    options.refetch();
  };

  onMount(() => {
    const cleanupPosterListener = onPosterPublished(refetchWhenUploadModalClosed);
    const cleanupPosterDeleteListener = onPosterDeleted(refetchWhenUploadModalClosed);

    const cleanupLikeListener = onPosterLiked(({ posterId }) => {
      options.onPosterLike(posterId);
    });

    const cleanupUnlikeListener = onPosterUnliked(({ posterId }) => {
      options.onPosterUnlike(posterId);
    });

    onCleanup(() => {
      cleanupPosterListener();
      cleanupPosterDeleteListener();
      cleanupLikeListener();
      cleanupUnlikeListener();
    });
  });

  createEffect(() => {
    if (!options.showUploadModal() && pendingRefetch) {
      pendingRefetch = false;
      options.refetch();
    }
  });
}
