import type { EventDetail } from '@/types/event';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';
import { createInFlightCache } from '@/lib/inFlightCache';
import { nowMs } from '@/lib/time';

type CacheTag = string;

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
  tags: CacheTag[];
}

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_EVENT_DETAIL_CACHE_ENTRIES = 200;
const BATCH_FETCH_LIMIT = 10;
const PUBLIC_SCOPE = 'public';

const detailCache = new Map<string, CacheEntry<EventDetail>>();
const tagIndex = new Map<CacheTag, Set<string>>();
const inFlightRequests = createInFlightCache<EventDetail | null>();
const inFlightBatchRequests = createInFlightCache<Record<string, EventDetail>>();
const inFlightBatchByPosterId = createInFlightCache<EventDetail | null>();
const invalidationListeners = new Set<(posterIds: string[]) => void>();

function isEntryValid(entry: CacheEntry<EventDetail>): boolean {
  return entry.expiresAt > nowMs();
}

function uniquePosterIds(posterIds: string[]): string[] {
  return Array.from(new Set(posterIds));
}

function buildBatchKey(posterIds: string[]): string {
  return `${PUBLIC_SCOPE}:${posterIds.slice().sort().join('|')}`;
}

function buildScopeKey(token?: string): string {
  return token ? `auth:${token}` : PUBLIC_SCOPE;
}

function buildCacheKey(posterId: string, token?: string): string {
  return `${posterId}::${buildScopeKey(token)}`;
}

function buildEntityTag(entityType: string, entityId: string): CacheTag {
  return `${entityType}:${entityId}`;
}

function getPosterIdFromCacheKey(cacheKey: string): string {
  return cacheKey.split('::')[0] ?? cacheKey;
}

function addTagsForCacheKey(cacheKey: string, tags: CacheTag[]): void {
  tags.forEach((tag) => {
    const existing = tagIndex.get(tag);
    if (existing) {
      existing.add(cacheKey);
      return;
    }
    tagIndex.set(tag, new Set([cacheKey]));
  });
}

function removeTagsForCacheKey(cacheKey: string, tags: CacheTag[]): void {
  tags.forEach((tag) => {
    const existing = tagIndex.get(tag);
    if (!existing) return;
    existing.delete(cacheKey);
    if (existing.size === 0) {
      tagIndex.delete(tag);
    }
  });
}

function normalizeCacheTags(tags: CacheTag[]): CacheTag[] {
  return Array.from(new Set(tags.filter(Boolean)));
}

function extractEventDetailTags(detail: EventDetail): CacheTag[] {
  const tags = new Set<CacheTag>();
  const responseTags = (detail as { cache_tags?: string[] }).cache_tags;
  if (Array.isArray(responseTags)) {
    responseTags.forEach((tag) => {
      if (tag) tags.add(tag);
    });
  }

  const curatorId = detail.poster?.curator?.curator_id;
  if (curatorId) {
    tags.add(buildEntityTag('curator', curatorId));
  }

  const posterId = detail.poster?.poster_id;
  if (posterId) {
    tags.add(buildEntityTag('poster', posterId));
  }

  const artistCredits = detail.poster?.artist_credits ?? [];
  artistCredits.forEach((credit) => {
    if (credit?.slug) {
      tags.add(buildEntityTag('artist', credit.slug));
    } else if (credit?.name) {
      tags.add(buildEntityTag('artist_name', credit.name));
    }
  });

  if (detail.venue?.entity_id !== undefined && detail.venue?.entity_id !== null) {
    tags.add(buildEntityTag('venue', String(detail.venue.entity_id)));
  }

  detail.performers?.forEach((performer) => {
    if (performer?.entity_id !== undefined && performer?.entity_id !== null) {
      tags.add(buildEntityTag('performer', String(performer.entity_id)));
    }
  });

  return Array.from(tags);
}

function getInFlightDetail(posterId: string, token?: string): Promise<EventDetail | null> | null {
  const cacheKey = buildCacheKey(posterId, token);
  return inFlightRequests.get(cacheKey) ?? inFlightBatchByPosterId.get(cacheKey) ?? null;
}

function hasInFlightDetail(posterId: string, token?: string): boolean {
  const cacheKey = buildCacheKey(posterId, token);
  return inFlightRequests.has(cacheKey) || inFlightBatchByPosterId.has(cacheKey);
}

function getMissingPosterIds(posterIds: string[]): string[] {
  return posterIds.filter((id) => !hasFreshEventDetail(id) && !hasInFlightDetail(id));
}

function chunkPosterIds(posterIds: string[], size: number): string[][] {
  const chunks: string[][] = [];
  for (let i = 0; i < posterIds.length; i += size) {
    chunks.push(posterIds.slice(i, i + size));
  }
  return chunks;
}

function collectCachedDetails(posterIds: string[]): Record<string, EventDetail> {
  const cachedDetails: Record<string, EventDetail> = {};
  posterIds.forEach((posterId) => {
    const cached = getCachedEventDetail(posterId);
    if (cached) {
      cachedDetails[posterId] = cached;
    }
  });
  return cachedDetails;
}

function fetchBatchAndCache(batch: string[]): Promise<Record<string, EventDetail>> {
  const batchKey = buildBatchKey(batch);
  const existing = inFlightBatchRequests.get(batchKey);
  if (existing) {
    return existing;
  }

  const request = inFlightBatchRequests.track(
    batchKey,
    fetchEventDetailsBatch(batch).then((result) => {
      Object.entries(result).forEach(([posterId, detail]) => {
        if (detail) {
          setCachedEventDetail(posterId, detail);
        }
      });
      return result;
    })
  );

  batch.forEach((posterId) => {
    const cacheKey = buildCacheKey(posterId);
    if (inFlightBatchByPosterId.has(cacheKey) || inFlightRequests.has(cacheKey)) {
      return;
    }
    const detailPromise = request.then((result) => result[posterId] ?? null);
    inFlightBatchByPosterId.track(cacheKey, detailPromise);
  });
  return request;
}

function evictIfNeeded(): void {
  while (detailCache.size > MAX_EVENT_DETAIL_CACHE_ENTRIES) {
    const oldestKey = detailCache.keys().next().value as string | undefined;
    if (!oldestKey) return;
    evictCacheKey(oldestKey);
  }
}

function evictCacheKey(cacheKey: string): void {
  const existing = detailCache.get(cacheKey);
  if (existing) {
    removeTagsForCacheKey(cacheKey, existing.tags);
  }
  detailCache.delete(cacheKey);
}

export function getCachedEventDetail(posterId: string, token?: string): EventDetail | null {
  const entry = detailCache.get(buildCacheKey(posterId, token));
  if (!entry) return null;
  if (!isEntryValid(entry)) {
    evictCacheKey(buildCacheKey(posterId, token));
    return null;
  }
  return entry.value;
}

export function hasFreshEventDetail(posterId: string, token?: string): boolean {
  const entry = detailCache.get(buildCacheKey(posterId, token));
  return !!entry && isEntryValid(entry);
}

export function setCachedEventDetail(
  posterId: string,
  detail: EventDetail,
  token?: string,
  tags?: CacheTag[]
): void {
  const cacheKey = buildCacheKey(posterId, token);
  const resolvedTags = normalizeCacheTags(tags ?? extractEventDetailTags(detail));
  const existing = detailCache.get(cacheKey);
  if (existing) {
    removeTagsForCacheKey(cacheKey, existing.tags);
  }
  detailCache.set(cacheKey, {
    value: detail,
    expiresAt: nowMs() + EVENT_DETAIL_TTL_MS,
    tags: resolvedTags,
  });
  addTagsForCacheKey(cacheKey, resolvedTags);
  evictIfNeeded();
}

export function invalidateEventDetailsByTag(tag: CacheTag): string[] {
  const cacheKeys = tagIndex.get(tag);
  if (!cacheKeys || cacheKeys.size === 0) return [];

  const posterIds = new Set<string>();
  Array.from(cacheKeys).forEach((cacheKey) => {
    posterIds.add(getPosterIdFromCacheKey(cacheKey));
    evictCacheKey(cacheKey);
    inFlightRequests.delete(cacheKey);
    inFlightBatchByPosterId.delete(cacheKey);
  });

  const invalidated = Array.from(posterIds);
  if (invalidated.length > 0) {
    invalidationListeners.forEach((listener) => listener(invalidated));
  }
  return invalidated;
}

export function invalidateEventDetailsByEntity(entityType: string, entityId: string): string[] {
  if (!entityType || !entityId) return [];
  return invalidateEventDetailsByTag(buildEntityTag(entityType, entityId));
}

export function subscribeEventDetailInvalidation(
  listener: (posterIds: string[]) => void
): () => void {
  invalidationListeners.add(listener);
  return () => {
    invalidationListeners.delete(listener);
  };
}

export async function fetchEventDetailCached(
  posterId: string,
  token?: string
): Promise<EventDetail | null> {
  const cacheKey = buildCacheKey(posterId, token);
  const cached = getCachedEventDetail(posterId, token);
  if (cached) {
    return cached;
  }

  const existing = getInFlightDetail(posterId, token);
  if (existing) {
    return existing;
  }

  const request = inFlightRequests.track(
    cacheKey,
    fetchEventDetail(posterId, token).then((detail) => {
      if (detail) {
        setCachedEventDetail(posterId, detail, token);
      }
      return detail;
    })
  );

  return request;
}

export async function prefetchEventDetail(posterId: string, token?: string): Promise<void> {
  if (hasFreshEventDetail(posterId, token)) {
    return;
  }
  try {
    await fetchEventDetailCached(posterId, token);
  } catch {
    // Prefetch failures are non-critical.
  }
}

export async function prefetchEventDetailsBatch(posterIds: string[]): Promise<void> {
  const uniqueIds = getMissingPosterIds(uniquePosterIds(posterIds)).slice(0, BATCH_FETCH_LIMIT);

  if (uniqueIds.length === 0) {
    return;
  }

  try {
    await fetchEventDetailsBatchCached(uniqueIds);
  } catch {
    // Batch prefetch failures are non-critical.
  }
}

export async function fetchEventDetailsBatchCached(
  posterIds: string[]
): Promise<Record<string, EventDetail>> {
  const uniqueIds = uniquePosterIds(posterIds);
  const cachedDetails = collectCachedDetails(uniqueIds);

  const missingIds = uniqueIds.filter((id) => !hasFreshEventDetail(id));
  if (missingIds.length === 0) {
    return cachedDetails;
  }

  const inFlightPromises: Array<Promise<[string, EventDetail | null]>> = [];
  const idsToFetch: string[] = [];

  missingIds.forEach((posterId) => {
    const inFlight = getInFlightDetail(posterId);
    if (inFlight) {
      inFlightPromises.push(
        inFlight.then((detail) => [posterId, detail])
      );
    } else {
      idsToFetch.push(posterId);
    }
  });

  const batches = chunkPosterIds(idsToFetch, BATCH_FETCH_LIMIT);
  const batchPromises = batches.map(fetchBatchAndCache);

  const batchResults = await Promise.all(batchPromises);
  batchResults.forEach((result) => {
    Object.entries(result).forEach(([posterId, detail]) => {
      if (detail) {
        cachedDetails[posterId] = detail;
      }
    });
  });

  if (inFlightPromises.length > 0) {
    const inflightResults = await Promise.all(inFlightPromises);
    inflightResults.forEach(([posterId, detail]) => {
      if (detail) {
        cachedDetails[posterId] = detail;
      }
    });
  }

  return cachedDetails;
}

export function clearEventDetailCache(): void {
  detailCache.clear();
  tagIndex.clear();
  invalidationListeners.clear();
  inFlightRequests.clear();
  inFlightBatchRequests.clear();
  inFlightBatchByPosterId.clear();
}
