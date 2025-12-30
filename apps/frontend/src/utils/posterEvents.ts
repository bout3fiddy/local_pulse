const POSTER_PUBLISHED_EVENT = 'poster:published';

export interface PosterPublishedDetail {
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
