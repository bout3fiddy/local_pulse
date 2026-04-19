import type { EventsResponse } from '@localpulse/api-contracts';
import { clearVersionedCache, readVersionedCache, writeVersionedCache } from '@/lib/cache/storageCache';

const CACHE_VERSION = 1;
const CACHE_KEY = `localpulse.events.v${CACHE_VERSION}`;
const EVENT_LIST_CACHE_TTL_MS = 60 * 1000;
const STORAGE_TEST_KEY = `${CACHE_KEY}.storage-test`;

function isEventsResponse(value: unknown): value is EventsResponse {
  if (!value || typeof value !== 'object') return false;
  const candidate = value as EventsResponse;
  return Array.isArray(candidate.events);
}

export function readEventListCache(): EventsResponse | null {
  const cached = readVersionedCache<EventsResponse>(CACHE_KEY, CACHE_VERSION, {
    ttlMs: EVENT_LIST_CACHE_TTL_MS,
    testKey: STORAGE_TEST_KEY,
    validate: isEventsResponse,
  });

  return cached?.value ?? null;
}

export function writeEventListCache(data: EventsResponse): void {
  writeVersionedCache(CACHE_KEY, CACHE_VERSION, data, { testKey: STORAGE_TEST_KEY });
}

export function clearEventListCache(): void {
  clearVersionedCache(CACHE_KEY, { testKey: STORAGE_TEST_KEY });
}

export { EVENT_LIST_CACHE_TTL_MS };
