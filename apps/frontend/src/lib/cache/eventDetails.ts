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

function nowMs(): number {
  return Date.now();
}

function isEntryValid(entry: CacheEntry<EventDetail>): boolean {
  return entry.expiresAt > nowMs();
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
  const uniqueIds = Array.from(new Set(posterIds))
    .filter((id) => !hasFreshEventDetail(id))
    .slice(0, BATCH_FETCH_LIMIT);

  if (uniqueIds.length === 0) {
    return;
  }

  try {
    const result = await fetchEventDetailsBatch(uniqueIds);
    Object.entries(result).forEach(([posterId, detail]) => {
      if (detail) {
        setCachedEventDetail(posterId, detail);
      }
    });
  } catch {
    // Batch prefetch failures are non-critical.
  }
}

export function clearEventDetailCache(): void {
  detailCache.clear();
  inFlightRequests.clear();
}
