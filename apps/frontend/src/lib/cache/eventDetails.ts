import type { EventDetail } from '@/types/event';
import {
  createEventDetailCacheState,
  type CacheTag,
} from './eventDetailCacheState';
import { createEventDetailBatchFetcher } from './eventDetailBatchFetcher';
import { createEventDetailInvalidationBus } from './eventDetailInvalidationBus';

const cacheState = createEventDetailCacheState();
const batchFetcher = createEventDetailBatchFetcher(cacheState);
const invalidationBus = createEventDetailInvalidationBus();

export function getCachedEventDetail(posterId: string, token?: string): EventDetail | null {
  return cacheState.getCachedDetail(posterId, token);
}

export function hasFreshEventDetail(posterId: string, token?: string): boolean {
  return cacheState.hasFreshDetail(posterId, token);
}

export function setCachedEventDetail(
  posterId: string,
  detail: EventDetail,
  token?: string,
  tags?: CacheTag[]
): void {
  cacheState.setCachedDetail(posterId, detail, token, tags);
}

export function invalidateEventDetailsByTag(tag: CacheTag): string[] {
  const invalidation = cacheState.invalidateByTag(tag);
  if (invalidation.posterIds.length === 0) {
    return [];
  }

  batchFetcher.deleteInFlightByCacheKeys(invalidation.cacheKeys);
  invalidationBus.notify(invalidation.posterIds);
  return invalidation.posterIds;
}

export function invalidateEventDetailsByEntity(entityType: string, entityId: string): string[] {
  if (!entityType || !entityId) return [];
  return invalidateEventDetailsByTag(cacheState.getEntityTag(entityType, entityId));
}

export function subscribeEventDetailInvalidation(
  listener: (posterIds: string[]) => void
): () => void {
  return invalidationBus.subscribe(listener);
}

export async function fetchEventDetailCached(
  posterId: string,
  token?: string
): Promise<EventDetail | null> {
  return batchFetcher.fetchDetailCached(posterId, token);
}

export async function prefetchEventDetail(posterId: string, token?: string): Promise<void> {
  await batchFetcher.prefetchDetail(posterId, token);
}

export async function prefetchEventDetailsBatch(posterIds: string[]): Promise<void> {
  await batchFetcher.prefetchBatch(posterIds);
}

export async function fetchEventDetailsBatchCached(
  posterIds: string[]
): Promise<Record<string, EventDetail>> {
  return batchFetcher.fetchBatchCached(posterIds);
}

export function clearEventDetailCache(): void {
  cacheState.clear();
  invalidationBus.clear();
  batchFetcher.clear();
}
