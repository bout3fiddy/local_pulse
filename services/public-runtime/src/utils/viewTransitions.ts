export type PosterTransitionSource = 'grid' | 'featured';

export function getPosterViewTransitionName(
  posterId: string,
  source: PosterTransitionSource
): string {
  return `poster-${source}-${posterId}`;
}

export function getPosterCardViewTransitionName(
  posterId: string,
  source: PosterTransitionSource
): string {
  return `poster-card-${source}-${posterId}`;
}
