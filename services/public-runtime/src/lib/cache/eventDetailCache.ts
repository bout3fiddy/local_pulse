import type { EventDetail } from '@/types/event';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';
import { createInFlightCache } from '@/lib/inFlightCache';
import { nowMs } from '@/lib/time';

// --- Configuration ---

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_CACHE_ENTRIES = 200;
const BATCH_FETCH_LIMIT = 10;
const PUBLIC_SCOPE = 'public';

// --- Types ---

export type CacheTag = string;

interface CacheEntry {
  value: EventDetail;
  expiresAt: number;
  tags: CacheTag[];
}

// --- Helpers ---

function buildCacheKey(posterId: string, token?: string): string {
  return `${posterId}::${token ? `auth:${token}` : PUBLIC_SCOPE}`;
}

function buildEntityTag(entityType: string, entityId: string): CacheTag {
  return `${entityType}:${entityId}`;
}

function extractEventDetailTags(detail: EventDetail): CacheTag[] {
  const tags = new Set<CacheTag>();
  const responseTags = (detail as { cache_tags?: string[] }).cache_tags;
  if (Array.isArray(responseTags)) {
    responseTags.forEach((tag) => {
      if (tag) tags.add(tag);
    });
  }

  const posterId = detail.poster?.poster_id;
  if (posterId) tags.add(buildEntityTag('poster', posterId));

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

function chunkArray(items: string[], size: number): string[][] {
  const chunks: string[][] = [];
  for (let i = 0; i < items.length; i += size) {
    chunks.push(items.slice(i, i + size));
  }
  return chunks;
}

// --- Cache State (simple Map + TTL, no bidirectional tag index) ---

const detailCache = new Map<string, CacheEntry>();

function isEntryValid(entry: CacheEntry): boolean {
  return entry.expiresAt > nowMs();
}

function evictOldest(): void {
  while (detailCache.size > MAX_CACHE_ENTRIES) {
    const oldestKey = detailCache.keys().next().value as string | undefined;
    if (!oldestKey) return;
    detailCache.delete(oldestKey);
  }
}

// --- Cache Read/Write ---

export function getCachedDetail(posterId: string, token?: string): EventDetail | null {
  const cacheKey = buildCacheKey(posterId, token);
  const entry = detailCache.get(cacheKey);
  if (!entry) return null;
  if (!isEntryValid(entry)) {
    detailCache.delete(cacheKey);
    return null;
  }
  return entry.value;
}

export function hasFreshDetail(posterId: string, token?: string): boolean {
  const entry = detailCache.get(buildCacheKey(posterId, token));
  return !!entry && isEntryValid(entry);
}

export function setCachedDetail(
  posterId: string,
  detail: EventDetail,
  token?: string,
  tags?: CacheTag[]
): void {
  const cacheKey = buildCacheKey(posterId, token);
  const resolvedTags = tags
    ? Array.from(new Set(tags.filter(Boolean)))
    : extractEventDetailTags(detail);
  detailCache.set(cacheKey, {
    value: detail,
    expiresAt: nowMs() + EVENT_DETAIL_TTL_MS,
    tags: resolvedTags,
  });
  evictOldest();
}

// --- Invalidation (linear scan over <=200 entries) ---

const invalidationListeners = new Set<(posterIds: string[]) => void>();

export function subscribeInvalidation(listener: (posterIds: string[]) => void): () => void {
  invalidationListeners.add(listener);
  return () => {
    invalidationListeners.delete(listener);
  };
}

export function invalidateByTag(tag: CacheTag): string[] {
  const evictedPosterIds = new Set<string>();

  for (const [cacheKey, entry] of detailCache) {
    if (entry.tags.includes(tag)) {
      detailCache.delete(cacheKey);
      inFlightRequests.delete(cacheKey);
      inFlightBatchByPosterId.delete(cacheKey);
      evictedPosterIds.add(cacheKey.split('::')[0] ?? cacheKey);
    }
  }

  const posterIds = Array.from(evictedPosterIds);
  if (posterIds.length > 0) {
    invalidationListeners.forEach((listener) => listener(posterIds));
  }
  return posterIds;
}

export function invalidateByEntity(entityType: string, entityId: string): string[] {
  if (!entityType || !entityId) return [];
  return invalidateByTag(buildEntityTag(entityType, entityId));
}

// --- In-Flight Deduplication ---

const inFlightRequests = createInFlightCache<EventDetail | null>();
const inFlightBatchRequests = createInFlightCache<Record<string, EventDetail>>();
const inFlightBatchByPosterId = createInFlightCache<EventDetail | null>();

function getInFlightDetail(posterId: string, token?: string): Promise<EventDetail | null> | null {
  const cacheKey = buildCacheKey(posterId, token);
  return inFlightRequests.get(cacheKey) ?? inFlightBatchByPosterId.get(cacheKey) ?? null;
}

function hasInFlightDetail(posterId: string, token?: string): boolean {
  const cacheKey = buildCacheKey(posterId, token);
  return inFlightRequests.has(cacheKey) || inFlightBatchByPosterId.has(cacheKey);
}

// --- Fetch Operations ---

function fetchBatchAndCache(batch: string[]): Promise<Record<string, EventDetail>> {
  const batchKey = `${PUBLIC_SCOPE}:${batch.slice().sort().join('|')}`;
  const existing = inFlightBatchRequests.get(batchKey);
  if (existing) return existing;

  const request = inFlightBatchRequests.track(
    batchKey,
    fetchEventDetailsBatch(batch).then((result) => {
      Object.entries(result).forEach(([posterId, detail]) => {
        if (detail) setCachedDetail(posterId, detail);
      });
      return result;
    })
  );

  batch.forEach((posterId) => {
    const cacheKey = buildCacheKey(posterId);
    if (inFlightBatchByPosterId.has(cacheKey) || inFlightRequests.has(cacheKey)) return;
    inFlightBatchByPosterId.track(cacheKey, request.then((r) => r[posterId] ?? null));
  });

  return request;
}

export async function fetchDetailCached(
  posterId: string,
  token?: string
): Promise<EventDetail | null> {
  const cached = getCachedDetail(posterId, token);
  if (cached) return cached;

  const existing = getInFlightDetail(posterId, token);
  if (existing) return existing;

  const cacheKey = buildCacheKey(posterId, token);
  return inFlightRequests.track(
    cacheKey,
    fetchEventDetail(posterId, token).then((detail) => {
      if (detail) setCachedDetail(posterId, detail, token);
      return detail;
    })
  );
}

export async function prefetchDetail(posterId: string, token?: string): Promise<void> {
  if (hasFreshDetail(posterId, token)) return;
  try {
    await fetchDetailCached(posterId, token);
  } catch {
    // Prefetch failures are non-critical.
  }
}

export async function fetchBatchCached(
  posterIds: string[]
): Promise<Record<string, EventDetail>> {
  const ids = Array.from(new Set(posterIds));
  const cachedDetails: Record<string, EventDetail> = {};

  ids.forEach((posterId) => {
    const cached = getCachedDetail(posterId);
    if (cached) cachedDetails[posterId] = cached;
  });

  const missingIds = ids.filter((posterId) => !hasFreshDetail(posterId));
  if (missingIds.length === 0) return cachedDetails;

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

  const batchResults = await Promise.all(chunkArray(idsToFetch, BATCH_FETCH_LIMIT).map(fetchBatchAndCache));
  batchResults.forEach((result) => {
    Object.entries(result).forEach(([posterId, detail]) => {
      if (detail) cachedDetails[posterId] = detail;
    });
  });

  if (inFlightPromises.length > 0) {
    const inFlightResults = await Promise.all(inFlightPromises);
    inFlightResults.forEach(([posterId, detail]) => {
      if (detail) cachedDetails[posterId] = detail;
    });
  }

  return cachedDetails;
}

export async function prefetchBatch(posterIds: string[]): Promise<void> {
  const ids = Array.from(new Set(posterIds))
    .filter((posterId) => !hasFreshDetail(posterId) && !hasInFlightDetail(posterId))
    .slice(0, BATCH_FETCH_LIMIT);
  if (ids.length === 0) return;

  try {
    await fetchBatchCached(ids);
  } catch {
    // Batch prefetch failures are non-critical.
  }
}

// --- Clear ---

export function clearAll(): void {
  detailCache.clear();
  invalidationListeners.clear();
  inFlightRequests.clear();
  inFlightBatchRequests.clear();
  inFlightBatchByPosterId.clear();
}
