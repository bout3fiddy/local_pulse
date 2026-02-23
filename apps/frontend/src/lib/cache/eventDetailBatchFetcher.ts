import type { EventDetail } from '@/types/event';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';
import { createInFlightCache } from '@/lib/inFlightCache';
import type { EventDetailCacheState } from './eventDetailCacheState';

const BATCH_FETCH_LIMIT = 10;
const PUBLIC_SCOPE = 'public';

export interface EventDetailBatchFetcher {
  hasInFlightDetail: (posterId: string, token?: string) => boolean;
  fetchDetailCached: (posterId: string, token?: string) => Promise<EventDetail | null>;
  prefetchDetail: (posterId: string, token?: string) => Promise<void>;
  prefetchBatch: (posterIds: string[]) => Promise<void>;
  fetchBatchCached: (posterIds: string[]) => Promise<Record<string, EventDetail>>;
  deleteInFlightByCacheKeys: (cacheKeys: string[]) => void;
  clear: () => void;
}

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

export function createEventDetailBatchFetcher(cacheState: EventDetailCacheState): EventDetailBatchFetcher {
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
