import type { EventDetail } from '@/types/event';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
}

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_EVENT_DETAIL_CACHE_ENTRIES = 200;
const BATCH_FETCH_LIMIT = 10;

const detailCache = new Map<string, CacheEntry<EventDetail>>();
const inFlightRequests = new Map<string, Promise<EventDetail | null>>();
const inFlightBatchRequests = new Map<string, Promise<Record<string, EventDetail>>>();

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
  return posterIds.slice().sort().join('|');
}

function getMissingPosterIds(posterIds: string[]): string[] {
  return posterIds.filter((id) => !hasFreshEventDetail(id));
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
  return request;
}

function evictIfNeeded(): void {
  while (detailCache.size > MAX_EVENT_DETAIL_CACHE_ENTRIES) {
    const oldestKey = detailCache.keys().next().value as string | undefined;
    if (!oldestKey) return;
    detailCache.delete(oldestKey);
  }
}

export function getCachedEventDetail(posterId: string): EventDetail | null {
  const entry = detailCache.get(posterId);
  if (!entry) return null;
  if (!isEntryValid(entry)) {
    detailCache.delete(posterId);
    return null;
  }
  return entry.value;
}

export function hasFreshEventDetail(posterId: string): boolean {
  const entry = detailCache.get(posterId);
  return !!entry && isEntryValid(entry);
}

export function setCachedEventDetail(posterId: string, detail: EventDetail): void {
  detailCache.set(posterId, { value: detail, expiresAt: nowMs() + EVENT_DETAIL_TTL_MS });
  evictIfNeeded();
}

export async function fetchEventDetailCached(posterId: string): Promise<EventDetail | null> {
  const cached = getCachedEventDetail(posterId);
  if (cached) {
    return cached;
  }

  const existing = inFlightRequests.get(posterId);
  if (existing) {
    return existing;
  }

  const request = fetchEventDetail(posterId)
    .then((detail) => {
      if (detail) {
        setCachedEventDetail(posterId, detail);
      }
      return detail;
    })
    .finally(() => {
      inFlightRequests.delete(posterId);
    });

  inFlightRequests.set(posterId, request);
  return request;
}

export async function prefetchEventDetail(posterId: string): Promise<void> {
  if (hasFreshEventDetail(posterId)) {
    return;
  }
  try {
    await fetchEventDetailCached(posterId);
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

  const missingIds = getMissingPosterIds(uniqueIds);
  if (missingIds.length === 0) {
    return cachedDetails;
  }

  const batches = chunkPosterIds(missingIds, BATCH_FETCH_LIMIT);
  const batchPromises = batches.map(fetchBatchAndCache);

  const batchResults = await Promise.all(batchPromises);
  batchResults.forEach((result) => {
    Object.entries(result).forEach(([posterId, detail]) => {
      if (detail) {
        cachedDetails[posterId] = detail;
      }
    });
  });

  return cachedDetails;
}

export function clearEventDetailCache(): void {
  detailCache.clear();
  inFlightRequests.clear();
  inFlightBatchRequests.clear();
}
