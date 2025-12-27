/**
 * Filter state management hook with URL synchronization.
 * 
 * Features:
 * - Reactive filter state using Solid.js signals
 * - Bidirectional URL sync (state <-> query params)
 * - Type-safe filter values
 * - Easy integration with API queries
 */

import { createSignal, createEffect, onMount, createMemo } from 'solid-js';
import { useSearchParams } from '@solidjs/router';
import type { EventsQuery } from '@/types/event';

/**
 * Date bucket options for filtering events by time.
 */
export type DateBucket = 
  | 'today'
  | 'tomorrow'
  | 'this_week'
  | 'this_weekend'
  | 'next_week'
  | 'this_month'
  | 'all';

/**
 * Filter state shape.
 */
export interface FilterState {
  city: string | null;
  event_type: string | null;
  genre: string | null;
  venue: string | null;
  date_bucket: DateBucket | null;
}

/**
 * Default empty filter state.
 */
const DEFAULT_FILTERS: FilterState = {
  city: null,
  event_type: null,
  genre: null,
  venue: null,
  date_bucket: null,
};

/**
 * Valid date bucket values for type guard.
 */
const VALID_DATE_BUCKETS: DateBucket[] = [
  'today',
  'tomorrow',
  'this_week',
  'this_weekend',
  'next_week',
  'this_month',
  'all',
];

/**
 * Type guard for DateBucket values.
 */
function isValidDateBucket(value: string | null): value is DateBucket {
  return value !== null && VALID_DATE_BUCKETS.includes(value as DateBucket);
}

/**
 * Parse URL search params into filter state.
 */
function parseUrlParams(params: URLSearchParams): FilterState {
  const dateBucket = params.get('date_bucket');
  
  return {
    city: params.get('city') || null,
    event_type: params.get('event_type') || null,
    genre: params.get('genre') || null,
    venue: params.get('venue') || null,
    date_bucket: isValidDateBucket(dateBucket) ? dateBucket : null,
  };
}

/**
 * Convert filter state to URL search params.
 */
function filtersToParams(filters: FilterState): Record<string, string> {
  const params: Record<string, string> = {};
  
  if (filters.city) params.city = filters.city;
  if (filters.event_type) params.event_type = filters.event_type;
  if (filters.genre) params.genre = filters.genre;
  if (filters.venue) params.venue = filters.venue;
  if (filters.date_bucket && filters.date_bucket !== 'all') {
    params.date_bucket = filters.date_bucket;
  }
  
  return params;
}

/**
 * Convert filter state to EventsQuery for API calls.
 */
function filtersToQuery(filters: FilterState, limit: number = 50, offset: number = 0): EventsQuery {
  return {
    city: filters.city ?? undefined,
    event_type: filters.event_type ?? undefined,
    genre: filters.genre ?? undefined,
    venue: filters.venue ?? undefined,
    date_bucket: filters.date_bucket && filters.date_bucket !== 'all' 
      ? filters.date_bucket 
      : undefined,
    limit,
    offset,
  };
}

/**
 * Check if any filters are active.
 */
function hasActiveFilters(filters: FilterState): boolean {
  return !!(
    filters.city ||
    filters.event_type ||
    filters.genre ||
    filters.venue ||
    (filters.date_bucket && filters.date_bucket !== 'all')
  );
}

/**
 * Count number of active filters.
 */
function countActiveFilters(filters: FilterState): number {
  let count = 0;
  if (filters.city) count++;
  if (filters.event_type) count++;
  if (filters.genre) count++;
  if (filters.venue) count++;
  if (filters.date_bucket && filters.date_bucket !== 'all') count++;
  return count;
}

/**
 * Hook for managing filter state with URL synchronization.
 * 
 * @returns Object with filter state, setters, and utilities
 */
export function useFilters() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [filters, setFilters] = createSignal<FilterState>(DEFAULT_FILTERS);
  const [initialized, setInitialized] = createSignal(false);
  
  // Initialize filters from URL on mount
  onMount(() => {
    const urlParams = new URLSearchParams(window.location.search);
    const initialFilters = parseUrlParams(urlParams);
    setFilters(initialFilters);
    setInitialized(true);
  });
  
  // Sync filters to URL when they change (after initialization)
  createEffect(() => {
    if (!initialized()) return;
    
    const currentFilters = filters();
    const params = filtersToParams(currentFilters);
    
    // Use replace to avoid polluting history for filter changes
    setSearchParams(params, { replace: true });
  });
  
  // Individual filter setters
  const setCity = (city: string | null) => {
    setFilters(prev => ({ ...prev, city }));
  };
  
  const setEventType = (event_type: string | null) => {
    setFilters(prev => ({ ...prev, event_type }));
  };
  
  const setGenre = (genre: string | null) => {
    setFilters(prev => ({ ...prev, genre }));
  };
  
  const setVenue = (venue: string | null) => {
    setFilters(prev => ({ ...prev, venue }));
  };
  
  const setDateBucket = (date_bucket: DateBucket | null) => {
    setFilters(prev => ({ ...prev, date_bucket }));
  };
  
  // Reset all filters
  const resetFilters = () => {
    setFilters(DEFAULT_FILTERS);
  };
  
  // Clear a specific filter
  const clearFilter = (key: keyof FilterState) => {
    setFilters(prev => ({ ...prev, [key]: null }));
  };
  
  // Computed values
  const query = createMemo(() => filtersToQuery(filters()));
  const isFiltered = createMemo(() => hasActiveFilters(filters()));
  const activeCount = createMemo(() => countActiveFilters(filters()));
  
  return {
    // State
    filters,
    initialized,
    
    // Setters
    setFilters,
    setCity,
    setEventType,
    setGenre,
    setVenue,
    setDateBucket,
    
    // Actions
    resetFilters,
    clearFilter,
    
    // Computed
    query,
    isFiltered,
    activeCount,
  };
}

export type UseFiltersReturn = ReturnType<typeof useFilters>;
