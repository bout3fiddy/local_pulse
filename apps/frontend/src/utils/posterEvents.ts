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

export function dispatchPosterPublished(posterId: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<PosterPublishedDetail>(POSTER_PUBLISHED_EVENT, {
      detail: { posterId },
    })
  );
}

export function dispatchPosterDeleted(posterId: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<PosterPublishedDetail>(POSTER_DELETED_EVENT, {
      detail: { posterId },
    })
  );
}

export function onPosterPublished(
  handler: (detail: PosterPublishedDetail) => void
): () => void {
  if (typeof window === 'undefined') {
    return () => {};
  }

  const listener = (event: Event) => {
    const customEvent = event as CustomEvent<PosterPublishedDetail>;
    if (!customEvent.detail?.posterId) return;
    handler(customEvent.detail);
  };

  window.addEventListener(POSTER_PUBLISHED_EVENT, listener);

  return () => {
    window.removeEventListener(POSTER_PUBLISHED_EVENT, listener);
  };
}

export function onPosterDeleted(
  handler: (detail: PosterPublishedDetail) => void
): () => void {
  if (typeof window === 'undefined') {
    return () => {};
  }

  const listener = (event: Event) => {
    const customEvent = event as CustomEvent<PosterPublishedDetail>;
    if (!customEvent.detail?.posterId) return;
    handler(customEvent.detail);
  };

  window.addEventListener(POSTER_DELETED_EVENT, listener);

  return () => {
    window.removeEventListener(POSTER_DELETED_EVENT, listener);
  };
}

export function dispatchPosterLiked(posterId: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<PosterLikeDetail>(POSTER_LIKED_EVENT, {
      detail: { posterId },
    })
  );
}

export function dispatchPosterUnliked(posterId: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<PosterLikeDetail>(POSTER_UNLIKED_EVENT, {
      detail: { posterId },
    })
  );
}

export function onPosterLiked(
  handler: (detail: PosterLikeDetail) => void
): () => void {
  if (typeof window === 'undefined') {
    return () => {};
  }

  const listener = (event: Event) => {
    const customEvent = event as CustomEvent<PosterLikeDetail>;
    if (!customEvent.detail?.posterId) return;
    handler(customEvent.detail);
  };

  window.addEventListener(POSTER_LIKED_EVENT, listener);

  return () => {
    window.removeEventListener(POSTER_LIKED_EVENT, listener);
  };
}

export function onPosterUnliked(
  handler: (detail: PosterLikeDetail) => void
): () => void {
  if (typeof window === 'undefined') {
    return () => {};
  }

  const listener = (event: Event) => {
    const customEvent = event as CustomEvent<PosterLikeDetail>;
    if (!customEvent.detail?.posterId) return;
    handler(customEvent.detail);
  };

  window.addEventListener(POSTER_UNLIKED_EVENT, listener);

  return () => {
    window.removeEventListener(POSTER_UNLIKED_EVENT, listener);
  };
}
