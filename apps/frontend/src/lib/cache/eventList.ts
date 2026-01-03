import type { EventsResponse } from '@/types/event';

interface EventListCachePayload {
  version: number;
  updatedAt: string;
  data: EventsResponse;
}

const CACHE_VERSION = 1;
const CACHE_KEY = `localpulse.events.v${CACHE_VERSION}`;
const EVENT_LIST_CACHE_TTL_MS = 60 * 1000;
const STORAGE_TEST_KEY = `${CACHE_KEY}.storage-test`;

function nowMs(): number {
  return Date.now();
}

function storageAvailable(): boolean {
  if (typeof localStorage === 'undefined') {
    return false;
  }

  if (typeof localStorage.setItem !== 'function') {
    return false;
  }

  try {
    localStorage.setItem(STORAGE_TEST_KEY, STORAGE_TEST_KEY);
    localStorage.removeItem(STORAGE_TEST_KEY);
    return true;
  } catch {
    // Safe to skip cache if storage is unavailable (private mode or quota).
    return false;
  }
}

export function readEventListCache(): EventsResponse | null {
  if (!storageAvailable()) {
    return null;
  }

  const raw = localStorage.getItem(CACHE_KEY);
  if (!raw) {
    return null;
  }

  try {
    const parsed = JSON.parse(raw) as EventListCachePayload;
    if (!parsed || parsed.version !== CACHE_VERSION || !parsed.data) {
      return null;
    }

    const updatedAt = Date.parse(parsed.updatedAt);
    if (Number.isNaN(updatedAt)) {
      return null;
    }

    if (nowMs() - updatedAt > EVENT_LIST_CACHE_TTL_MS) {
      return null;
    }

    return parsed.data;
  } catch {
    // Corrupt cache should be ignored to avoid breaking the UI.
    return null;
  }
}

export function writeEventListCache(data: EventsResponse): void {
  if (!storageAvailable()) {
    return;
  }

  const payload: EventListCachePayload = {
    version: CACHE_VERSION,
    updatedAt: new Date().toISOString(),
    data,
  };

  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify(payload));
  } catch {
    // Cache write failures are non-critical; ignore to keep UI responsive.
  }
}

export function clearEventListCache(): void {
  if (!storageAvailable()) {
    return;
  }

  try {
    localStorage.removeItem(CACHE_KEY);
  } catch {
    // Cache clear failures are non-critical; ignore.
  }
}

export { EVENT_LIST_CACHE_TTL_MS };
