import type { EventDetail } from '@/types/event';
import {
  clearAll,
  fetchBatchCached,
  fetchDetailCached,
  getCachedDetail,
  hasFreshDetail,
  invalidateByEntity,
  invalidateByTag,
  prefetchBatch,
  prefetchDetail,
  setCachedDetail,
  subscribeInvalidation,
  type CacheTag,
} from './eventDetailCache';

export function getCachedEventDetail(posterId: string, token?: string): EventDetail | null {
  return getCachedDetail(posterId, token);
}

export function hasFreshEventDetail(posterId: string, token?: string): boolean {
  return hasFreshDetail(posterId, token);
}

export function setCachedEventDetail(
  posterId: string,
  detail: EventDetail,
  token?: string,
  tags?: CacheTag[]
): void {
  setCachedDetail(posterId, detail, token, tags);
}

export function invalidateEventDetailsByTag(tag: CacheTag): string[] {
  return invalidateByTag(tag);
}

export function invalidateEventDetailsByEntity(entityType: string, entityId: string): string[] {
  return invalidateByEntity(entityType, entityId);
}

export function subscribeEventDetailInvalidation(
  listener: (posterIds: string[]) => void
): () => void {
  return subscribeInvalidation(listener);
}

export async function fetchEventDetailCached(
  posterId: string,
  token?: string
): Promise<EventDetail | null> {
  return fetchDetailCached(posterId, token);
}

export async function prefetchEventDetail(posterId: string, token?: string): Promise<void> {
  await prefetchDetail(posterId, token);
}

export async function prefetchEventDetailsBatch(posterIds: string[]): Promise<void> {
  await prefetchBatch(posterIds);
}

export async function fetchEventDetailsBatchCached(
  posterIds: string[]
): Promise<Record<string, EventDetail>> {
  return fetchBatchCached(posterIds);
}

export function clearEventDetailCache(): void {
  clearAll();
}
