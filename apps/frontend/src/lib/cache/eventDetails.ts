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

interface CacheInvalidationResult {
  posterIds: string[];
  cacheKeys: string[];
}

interface EventDetailCacheState {
  getCacheKey: (posterId: string, token?: string) => string;
  getEntityTag: (entityType: string, entityId: string) => CacheTag;
  getCachedDetail: (posterId: string, token?: string) => EventDetail | null;
  hasFreshDetail: (posterId: string, token?: string) => boolean;
  setCachedDetail: (posterId: string, detail: EventDetail, token?: string, tags?: CacheTag[]) => void;
  collectCachedDetails: (posterIds: string[]) => Record<string, EventDetail>;
  invalidateByTag: (tag: CacheTag) => CacheInvalidationResult;
  clear: () => void;
}

interface EventDetailBatchFetcher {
  hasInFlightDetail: (posterId: string, token?: string) => boolean;
  fetchDetailCached: (posterId: string, token?: string) => Promise<EventDetail | null>;
  prefetchDetail: (posterId: string, token?: string) => Promise<void>;
  prefetchBatch: (posterIds: string[]) => Promise<void>;
  fetchBatchCached: (posterIds: string[]) => Promise<Record<string, EventDetail>>;
  deleteInFlightByCacheKeys: (cacheKeys: string[]) => void;
  clear: () => void;
}

interface EventDetailInvalidationBus {
  subscribe: (listener: (posterIds: string[]) => void) => () => void;
  notify: (posterIds: string[]) => void;
  clear: () => void;
}

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_EVENT_DETAIL_CACHE_ENTRIES = 200;
const BATCH_FETCH_LIMIT = 10;
const PUBLIC_SCOPE = 'public';

function uniquePosterIds(posterIds: string[]): string[] {
  return Array.from(new Set(posterIds));
}

function chunkPosterIds(posterIds: string[], size: number): string[][] {
  const chunks: string[][] = [];
  for (let i = 0; i < posterIds.length; i += size) {
    chunks.push(posterIds.slice(i, i + size));
  }
  return chunks;
}

function createEventDetailCacheState(): EventDetailCacheState {
  const detailCache = new Map<string, CacheEntry<EventDetail>>();
  const tagIndex = new Map<CacheTag, Set<string>>();

  const isEntryValid = (entry: CacheEntry<EventDetail>): boolean => entry.expiresAt > nowMs();

  const buildScopeKey = (token?: string): string => (token ? `auth:${token}` : PUBLIC_SCOPE);

  const buildCacheKey = (posterId: string, token?: string): string => `${posterId}::${buildScopeKey(token)}`;

  const buildEntityTag = (entityType: string, entityId: string): CacheTag => `${entityType}:${entityId}`;

  const getPosterIdFromCacheKey = (cacheKey: string): string => cacheKey.split('::')[0] ?? cacheKey;

  const addTagsForCacheKey = (cacheKey: string, tags: CacheTag[]): void => {
    tags.forEach((tag) => {
      const existing = tagIndex.get(tag);
      if (existing) {
        existing.add(cacheKey);
        return;
      }
      tagIndex.set(tag, new Set([cacheKey]));
    });
  };

  const removeTagsForCacheKey = (cacheKey: string, tags: CacheTag[]): void => {
    tags.forEach((tag) => {
      const existing = tagIndex.get(tag);
      if (!existing) return;
      existing.delete(cacheKey);
      if (existing.size === 0) {
        tagIndex.delete(tag);
      }
    });
  };

  const normalizeCacheTags = (tags: CacheTag[]): CacheTag[] => Array.from(new Set(tags.filter(Boolean)));

  const extractEventDetailTags = (detail: EventDetail): CacheTag[] => {
    const tags = new Set<CacheTag>();
    const responseTags = (detail as { cache_tags?: string[] }).cache_tags;
    if (Array.isArray(responseTags)) {
      responseTags.forEach((tag) => {
        if (tag) tags.add(tag);
      });
    }

    const posterId = detail.poster?.poster_id;
    if (posterId) {
      tags.add(buildEntityTag('poster', posterId));
    }

    if (detail.venue?.entity_id !== undefined && detail.venue?.entity_id !== null) {
      tags.add(buildEntityTag('venue', String(detail.venue.entity_id)));
    }

    detail.performers?.forEach((performer) => {
      if (performer?.entity_id !== undefined && performer?.entity_id !== null) {
        tags.add(buildEntityTag('performer', String(performer.entity_id)));
      }
    });

    return Array.from(tags);
  };

  const evictCacheKey = (cacheKey: string): void => {
    const existing = detailCache.get(cacheKey);
    if (existing) {
      removeTagsForCacheKey(cacheKey, existing.tags);
    }
    detailCache.delete(cacheKey);
  };

  const evictIfNeeded = (): void => {
    while (detailCache.size > MAX_EVENT_DETAIL_CACHE_ENTRIES) {
      const oldestKey = detailCache.keys().next().value as string | undefined;
      if (!oldestKey) {
        return;
      }
      evictCacheKey(oldestKey);
    }
  };

  const getCachedDetail = (posterId: string, token?: string): EventDetail | null => {
    const cacheKey = buildCacheKey(posterId, token);
    const entry = detailCache.get(cacheKey);
    if (!entry) return null;
    if (!isEntryValid(entry)) {
      evictCacheKey(cacheKey);
      return null;
    }
    return entry.value;
  };

  const hasFreshDetail = (posterId: string, token?: string): boolean => {
    const entry = detailCache.get(buildCacheKey(posterId, token));
    return !!entry && isEntryValid(entry);
  };

  const setCachedDetail = (
    posterId: string,
    detail: EventDetail,
    token?: string,
    tags?: CacheTag[]
  ): void => {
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
  };

  const collectCachedDetails = (posterIds: string[]): Record<string, EventDetail> => {
    const cachedDetails: Record<string, EventDetail> = {};
    posterIds.forEach((posterId) => {
      const cached = getCachedDetail(posterId);
      if (cached) {
        cachedDetails[posterId] = cached;
      }
    });
    return cachedDetails;
  };

  const invalidateByTag = (tag: CacheTag): CacheInvalidationResult => {
    const cacheKeys = tagIndex.get(tag);
    if (!cacheKeys || cacheKeys.size === 0) {
      return {
        posterIds: [],
        cacheKeys: [],
      };
    }

    const cacheKeysToEvict = Array.from(cacheKeys);
    const posterIds = Array.from(new Set(cacheKeysToEvict.map(getPosterIdFromCacheKey)));
    cacheKeysToEvict.forEach(evictCacheKey);

    return {
      posterIds,
      cacheKeys: cacheKeysToEvict,
    };
  };

  return {
    getCacheKey: buildCacheKey,
    getEntityTag: buildEntityTag,
    getCachedDetail,
    hasFreshDetail,
    setCachedDetail,
    collectCachedDetails,
    invalidateByTag,
    clear: () => {
      detailCache.clear();
      tagIndex.clear();
    },
  };
}

function createEventDetailBatchFetcher(cacheState: EventDetailCacheState): EventDetailBatchFetcher {
  const inFlightRequests = createInFlightCache<EventDetail | null>();
  const inFlightBatchRequests = createInFlightCache<Record<string, EventDetail>>();
  const inFlightBatchByPosterId = createInFlightCache<EventDetail | null>();

  const buildBatchKey = (posterIds: string[]): string => `${PUBLIC_SCOPE}:${posterIds.slice().sort().join('|')}`;

  const getInFlightDetail = (posterId: string, token?: string): Promise<EventDetail | null> | null => {
    const cacheKey = cacheState.getCacheKey(posterId, token);
    return inFlightRequests.get(cacheKey) ?? inFlightBatchByPosterId.get(cacheKey) ?? null;
  };

  const hasInFlightDetail = (posterId: string, token?: string): boolean => {
    const cacheKey = cacheState.getCacheKey(posterId, token);
    return inFlightRequests.has(cacheKey) || inFlightBatchByPosterId.has(cacheKey);
  };

  const fetchBatchAndCache = (batch: string[]): Promise<Record<string, EventDetail>> => {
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
            cacheState.setCachedDetail(posterId, detail);
          }
        });
        return result;
      })
    );

    batch.forEach((posterId) => {
      const cacheKey = cacheState.getCacheKey(posterId);
      if (inFlightBatchByPosterId.has(cacheKey) || inFlightRequests.has(cacheKey)) {
        return;
      }
      const detailPromise = request.then((result) => result[posterId] ?? null);
      inFlightBatchByPosterId.track(cacheKey, detailPromise);
    });

    return request;
  };

  const fetchDetailCached = async (posterId: string, token?: string): Promise<EventDetail | null> => {
    const cached = cacheState.getCachedDetail(posterId, token);
    if (cached) {
      return cached;
    }

    const existing = getInFlightDetail(posterId, token);
    if (existing) {
      return existing;
    }

    const cacheKey = cacheState.getCacheKey(posterId, token);
    return inFlightRequests.track(
      cacheKey,
      fetchEventDetail(posterId, token).then((detail) => {
        if (detail) {
          cacheState.setCachedDetail(posterId, detail, token);
        }
        return detail;
      })
    );
  };

  const prefetchDetail = async (posterId: string, token?: string): Promise<void> => {
    if (cacheState.hasFreshDetail(posterId, token)) {
      return;
    }
    try {
      await fetchDetailCached(posterId, token);
    } catch {
      // Prefetch failures are non-critical.
    }
  };

  const getMissingPosterIds = (posterIds: string[]): string[] =>
    posterIds.filter((posterId) => !cacheState.hasFreshDetail(posterId) && !hasInFlightDetail(posterId));

  const fetchBatchCached = async (posterIds: string[]): Promise<Record<string, EventDetail>> => {
    const uniqueIds = uniquePosterIds(posterIds);
    const cachedDetails = cacheState.collectCachedDetails(uniqueIds);

    const missingIds = uniqueIds.filter((posterId) => !cacheState.hasFreshDetail(posterId));
    if (missingIds.length === 0) {
      return cachedDetails;
    }

    const inFlightPromises: Array<Promise<[string, EventDetail | null]>> = [];
    const idsToFetch: string[] = [];

    missingIds.forEach((posterId) => {
      const inFlight = getInFlightDetail(posterId);
      if (inFlight) {
        inFlightPromises.push(inFlight.then((detail) => [posterId, detail]));
      } else {
        idsToFetch.push(posterId);
      }
    });

    const batches = chunkPosterIds(idsToFetch, BATCH_FETCH_LIMIT);
    const batchResults = await Promise.all(batches.map(fetchBatchAndCache));

    batchResults.forEach((result) => {
      Object.entries(result).forEach(([posterId, detail]) => {
        if (detail) {
          cachedDetails[posterId] = detail;
        }
      });
    });

    if (inFlightPromises.length > 0) {
      const inFlightResults = await Promise.all(inFlightPromises);
      inFlightResults.forEach(([posterId, detail]) => {
        if (detail) {
          cachedDetails[posterId] = detail;
        }
      });
    }

    return cachedDetails;
  };

  const prefetchBatch = async (posterIds: string[]): Promise<void> => {
    const uniqueIds = getMissingPosterIds(uniquePosterIds(posterIds)).slice(0, BATCH_FETCH_LIMIT);
    if (uniqueIds.length === 0) {
      return;
    }

    try {
      await fetchBatchCached(uniqueIds);
    } catch {
      // Batch prefetch failures are non-critical.
    }
  };

  return {
    hasInFlightDetail,
    fetchDetailCached,
    prefetchDetail,
    prefetchBatch,
    fetchBatchCached,
    deleteInFlightByCacheKeys: (cacheKeys) => {
      cacheKeys.forEach((cacheKey) => {
        inFlightRequests.delete(cacheKey);
        inFlightBatchByPosterId.delete(cacheKey);
      });
    },
    clear: () => {
      inFlightRequests.clear();
      inFlightBatchRequests.clear();
      inFlightBatchByPosterId.clear();
    },
  };
}

function createEventDetailInvalidationBus(): EventDetailInvalidationBus {
  const listeners = new Set<(posterIds: string[]) => void>();

  return {
    subscribe: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    notify: (posterIds) => {
      if (posterIds.length === 0) {
        return;
      }
      listeners.forEach((listener) => listener(posterIds));
    },
    clear: () => {
      listeners.clear();
    },
  };
}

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
