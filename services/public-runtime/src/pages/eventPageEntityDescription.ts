import type { Entity } from '@/types/event';

/** Check if a description is just raw social media handles/metadata, not real content. */
export function isRawSocialMetadata(desc: string): boolean {
  if (/^(instagram:|spotify:|soundcloud:|twitter:|facebook:|managed by)/i.test(desc.trim())) return true;
  const handleCount = (desc.match(/@\w+/g) || []).length;
  if (handleCount >= 2 && desc.length < 200) return true;
  return false;
}

/**
 * Single source-of-truth resolver for entity display descriptions.
 * Used by both collapsed EntityRow and expanded EntitySheet so the same
 * entity never shows conflicting copy on the same page.
 *
 * Precedence:
 * 1. Persisted entity.description (if not raw social metadata)
 * 2. SoundCloud description
 * 3. Spotify genres as a short bio line
 */
export function resolveEntityDescription(entity: Entity): string | null {
  const d = entity.description;
  if (typeof d === 'string' && d.length > 0 && !isRawSocialMetadata(d)) return d;
  const scDesc = entity.soundcloud?.description;
  if (scDesc && typeof scDesc === 'string' && scDesc.length > 10 && !isRawSocialMetadata(scDesc)) return scDesc;
  const genres = entity.spotify?.genres;
  if (genres && genres.length > 0) return genres.slice(0, 3).join(', ');
  return null;
}
