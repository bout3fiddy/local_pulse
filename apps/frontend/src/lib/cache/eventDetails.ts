import type { EventDetail } from '@/types/event';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
}

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_EVENT_DETAIL_CACHE_ENTRIES = 200;
const BATCH_FETCH_LIMIT = 10;
const PUBLIC_SCOPE = 'public';

const detailCache = new Map<string, CacheEntry<EventDetail>>();
const inFlightRequests = new Map<string, Promise<EventDetail | null>>();
const inFlightBatchRequests = new Map<string, Promise<Record<string, EventDetail>>>();
const inFlightBatchByPosterId = new Map<string, Promise<EventDetail | null>>();

function nowMs(): number {
  return Date.now();
}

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

function getInFlightDetail(posterId: string, token?: string): Promise<EventDetail | null> | null {
  const cacheKey = buildCacheKey(posterId, token);
  return (
    inFlightRequests.get(cacheKey) ??
    inFlightBatchByPosterId.get(cacheKey) ??
    null
  );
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

  const request = fetchEventDetailsBatch(batch)
    .then((result) => {
      Object.entries(result).forEach(([posterId, detail]) => {
        if (detail) {
          setCachedEventDetail(posterId, detail);
        }
      });
      return result;
    })
    .finally(() => {
      inFlightBatchRequests.delete(batchKey);
    });

  inFlightBatchRequests.set(batchKey, request);

  batch.forEach((posterId) => {
    const cacheKey = buildCacheKey(posterId);
    if (inFlightBatchByPosterId.has(cacheKey) || inFlightRequests.has(cacheKey)) {
      return;
    }
    let detailPromise: Promise<EventDetail | null>;
    detailPromise = request
      .then((result) => result[posterId] ?? null)
      .finally(() => {
        if (inFlightBatchByPosterId.get(cacheKey) === detailPromise) {
          inFlightBatchByPosterId.delete(cacheKey);
        }
      });
    inFlightBatchByPosterId.set(cacheKey, detailPromise);
  });
  return request;
}

function evictIfNeeded(): void {
  while (detailCache.size > MAX_EVENT_DETAIL_CACHE_ENTRIES) {
    const oldestKey = detailCache.keys().next().value as string | undefined;
    if (!oldestKey) return;
    detailCache.delete(oldestKey);
  }
}

export function getCachedEventDetail(posterId: string, token?: string): EventDetail | null {
  const entry = detailCache.get(buildCacheKey(posterId, token));
  if (!entry) return null;
  if (!isEntryValid(entry)) {
    detailCache.delete(buildCacheKey(posterId, token));
    return null;
  }
  return entry.value;
}

export function hasFreshEventDetail(posterId: string, token?: string): boolean {
  const entry = detailCache.get(buildCacheKey(posterId, token));
  return !!entry && isEntryValid(entry);
}

export function setCachedEventDetail(posterId: string, detail: EventDetail, token?: string): void {
  detailCache.set(buildCacheKey(posterId, token), { value: detail, expiresAt: nowMs() + EVENT_DETAIL_TTL_MS });
  evictIfNeeded();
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

  const request = fetchEventDetail(posterId, token)
    .then((detail) => {
      if (detail) {
        setCachedEventDetail(posterId, detail, token);
      }
      return detail;
    })
    .finally(() => {
      inFlightRequests.delete(cacheKey);
    });

  inFlightRequests.set(cacheKey, request);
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
  inFlightRequests.clear();
  inFlightBatchRequests.clear();
  inFlightBatchByPosterId.clear();
}
