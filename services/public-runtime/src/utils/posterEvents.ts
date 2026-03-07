const POSTER_PUBLISHED_EVENT = 'poster:published';
const POSTER_DELETED_EVENT = 'poster:deleted';
const POSTER_LIKED_EVENT = 'poster:liked';
const POSTER_UNLIKED_EVENT = 'poster:unliked';

export interface PosterPublishedDetail {
  posterId: string;
}

export interface PosterLikeDetail {
  posterId: string;
}

// ---------------------------------------------------------------------------
// Generic typed-event factories
// ---------------------------------------------------------------------------

function createTypedEventDispatcher<T extends { posterId: string }>(
  eventName: string
): (posterId: string) => void {
  return (posterId: string): void => {
    if (typeof window === 'undefined') return;
    window.dispatchEvent(
      new CustomEvent<T>(eventName, {
        detail: { posterId } as T,
      })
    );
  };
}

function createTypedEventListener<T extends { posterId: string }>(
  eventName: string
): (handler: (detail: T) => void) => () => void {
  return (handler: (detail: T) => void): (() => void) => {
    if (typeof window === 'undefined') {
      return () => {};
    }

    const listener = (event: Event) => {
      const customEvent = event as CustomEvent<T>;
      if (!customEvent.detail?.posterId) return;
      handler(customEvent.detail);
    };

    window.addEventListener(eventName, listener);

    return () => {
      window.removeEventListener(eventName, listener);
    };
  };
}

// ---------------------------------------------------------------------------
// Public API — signatures unchanged
// ---------------------------------------------------------------------------

export const dispatchPosterPublished =
  createTypedEventDispatcher<PosterPublishedDetail>(POSTER_PUBLISHED_EVENT);

export const dispatchPosterDeleted =
  createTypedEventDispatcher<PosterPublishedDetail>(POSTER_DELETED_EVENT);

export const dispatchPosterLiked =
  createTypedEventDispatcher<PosterLikeDetail>(POSTER_LIKED_EVENT);

export const dispatchPosterUnliked =
  createTypedEventDispatcher<PosterLikeDetail>(POSTER_UNLIKED_EVENT);

export const onPosterPublished =
  createTypedEventListener<PosterPublishedDetail>(POSTER_PUBLISHED_EVENT);

export const onPosterDeleted =
  createTypedEventListener<PosterPublishedDetail>(POSTER_DELETED_EVENT);

export const onPosterLiked =
  createTypedEventListener<PosterLikeDetail>(POSTER_LIKED_EVENT);

export const onPosterUnliked =
  createTypedEventListener<PosterLikeDetail>(POSTER_UNLIKED_EVENT);
