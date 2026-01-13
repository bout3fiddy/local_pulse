import { safeGetItem, safeRemoveItem, safeSetItem } from '@/lib/safeStorage';
import { nowMs } from '@/lib/time';

export interface VersionedCacheEntry<T> {
  value: T;
  updatedAt: string;
}

interface VersionedCachePayload<T> {
  version: number;
  updatedAt: string;
  value: T;
}

interface ReadVersionedCacheOptions<T> {
  ttlMs?: number;
  testKey?: string;
  validate?: (value: unknown) => value is T;
}

interface WriteVersionedCacheOptions {
  testKey?: string;
  updatedAt?: string;
}

export function readVersionedCache<T>(
  key: string,
  version: number,
  options: ReadVersionedCacheOptions<T> = {}
): VersionedCacheEntry<T> | null {
  const raw = safeGetItem(key, options.testKey);
  if (!raw) return null;

  let parsed: VersionedCachePayload<unknown> | null = null;
  try {
    parsed = JSON.parse(raw) as VersionedCachePayload<unknown>;
  } catch {
    return null;
  }

  if (!parsed || parsed.version !== version || !parsed.updatedAt) {
    return null;
  }

  const updatedAtMs = Date.parse(parsed.updatedAt);
  if (Number.isNaN(updatedAtMs)) {
    return null;
  }

  if (options.ttlMs !== undefined && nowMs() - updatedAtMs > options.ttlMs) {
    return null;
  }

  if (options.validate && !options.validate(parsed.value)) {
    return null;
  }

  return { value: parsed.value as T, updatedAt: parsed.updatedAt };
}

export function writeVersionedCache<T>(
  key: string,
  version: number,
  value: T,
  options: WriteVersionedCacheOptions = {}
): boolean {
  const updatedAt = options.updatedAt ?? new Date().toISOString();
  const payload: VersionedCachePayload<T> = {
    version,
    updatedAt,
    value,
  };
  return safeSetItem(key, JSON.stringify(payload), options.testKey);
}

export function clearVersionedCache(key: string, options: { testKey?: string } = {}): void {
  safeRemoveItem(key, options.testKey);
}
