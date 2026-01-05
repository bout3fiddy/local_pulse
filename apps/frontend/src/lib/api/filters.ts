import { api } from './client';
import type { FilterOptions } from '@/types/event';

const FILTERS_CACHE_TTL_MS = 5 * 60 * 1000;
const BUST_QUERY_KEY = 'bust';

interface FilterCacheEntry {
  value: FilterOptions;
  expiresAt: number;
}

let filterCache: FilterCacheEntry | null = null;

function nowMs(): number {
  return Date.now();
}

function isCacheValid(entry: FilterCacheEntry): boolean {
  return entry.expiresAt > nowMs();
}

export async function fetchFilters(options: { bust?: string | number } = {}): Promise<FilterOptions> {
  const hasBust = options.bust !== undefined && options.bust !== null;
  if (!hasBust && filterCache && isCacheValid(filterCache)) {
    return filterCache.value;
  }

  const query = hasBust ? `?${BUST_QUERY_KEY}=${encodeURIComponent(String(options.bust))}` : '';
  const result = await api.get<FilterOptions>(`/filters${query}`);

  filterCache = {
    value: result,
    expiresAt: nowMs() + FILTERS_CACHE_TTL_MS,
  };

  return result;
}

export function clearFilterOptionsCache(): void {
  filterCache = null;
}

export { FILTERS_CACHE_TTL_MS };
