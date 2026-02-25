import type { EventDetail } from '@/types/event';
import { nowMs } from '@/lib/time';

const EVENT_DETAIL_TTL_MS = 5 * 60 * 1000;
const MAX_EVENT_DETAIL_CACHE_ENTRIES = 200;
const PUBLIC_SCOPE = 'public';

export type CacheTag = string;

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
  tags: CacheTag[];
}

export interface CacheInvalidationResult {
  posterIds: string[];
  cacheKeys: string[];
}

export interface EventDetailCacheState {
  getCacheKey: (posterId: string, token?: string) => string;
  getEntityTag: (entityType: string, entityId: string) => CacheTag;
  getCachedDetail: (posterId: string, token?: string) => EventDetail | null;
  hasFreshDetail: (posterId: string, token?: string) => boolean;
  setCachedDetail: (posterId: string, detail: EventDetail, token?: string, tags?: CacheTag[]) => void;
  collectCachedDetails: (posterIds: string[]) => Record<string, EventDetail>;
  invalidateByTag: (tag: CacheTag) => CacheInvalidationResult;
  clear: () => void;
}

export function createEventDetailCacheState(): EventDetailCacheState {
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
