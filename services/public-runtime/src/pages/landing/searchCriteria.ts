import { searchEvents } from '@/lib/api';
import type { EventSummary, PublicTimeIntent } from '@localpulse/api-contracts';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';

/** Pure helpers + types for the Landing search flow. */

/**
 * Landing search accepts every intent the public REST surface advertises
 * (`today | weekend | upcoming`). WP-06 widened this alias from the prior
 * `today|weekend` hard-code so `PublicTimeIntent` is the sole source.
 *
 * UI-visibility note: the landing page currently wires `time_intent` via
 * URL state only (`?time=...`) — there is no visible chip control yet. An
 * `upcoming` chip is intentionally a follow-up product decision (see
 * WP-06 completion checklist); the type change here is a prerequisite so
 * the follow-up chip can reach 100% of the public surface without another
 * cross-cutting type migration.
 */
export type SearchTimeIntent = PublicTimeIntent;

/** Runtime guard mirroring {@link SearchTimeIntent}. */
export function isSearchTimeIntent(value: unknown): value is SearchTimeIntent {
  return value === 'today' || value === 'weekend' || value === 'upcoming';
}

export interface SearchRequestKey {
  query: string;
  nonce: number;
  timeIntent: SearchTimeIntent | null;
  city: string | null;
  timezone: string | null;
}

export interface SearchResourceResult {
  results: EventSummary[];
  nonce: number;
  error: Error | null;
}

export function normalizeSearchQuery(query: string): string {
  return query.trim();
}

export function hasSearchableQuery(query: string): boolean {
  return normalizeSearchQuery(query).length >= SEARCH_QUERY_MIN_LENGTH;
}

export function hasQuickFilters(
  timeIntent: SearchTimeIntent | null,
  city: string | null,
): boolean {
  return Boolean(timeIntent || city);
}

/**
 * A search request is "valid enough to fire" when either the user typed a
 * substantial query, or supplied a non-empty quick filter (time intent
 * and/or city).
 */
export function isSearchRequestValid(
  query: string,
  timeIntent: SearchTimeIntent | null,
  city: string | null,
): boolean {
  if (hasSearchableQuery(query)) return true;
  return Boolean(timeIntent || (city && normalizeSearchQuery(city)));
}

/**
 * Pick the city to send to the search API. The user's explicit city choice
 * wins; otherwise we fall back to the landing city-context hint so that
 * navigating from `/cities/amsterdam` filters results without an extra tap.
 */
export function resolveEffectiveSearchCity(
  explicitCity: string | null,
  cityContextCity: string | null,
): string | null {
  const normalizedExplicit = normalizeSearchQuery(explicitCity ?? '');
  if (normalizedExplicit) return normalizedExplicit;
  const normalizedContext = normalizeSearchQuery(cityContextCity ?? '');
  return normalizedContext || null;
}

/**
 * Build the key that drives the search resource. Bumps `nonce` so consumers
 * can detect stale responses (a late-arriving result with a nonce below the
 * current signal is discarded).
 */
export function buildSearchRequestKey(params: {
  query: string;
  previousNonce: number;
  timeIntent: SearchTimeIntent | null;
  city: string | null;
  timezone: string | null;
}): SearchRequestKey {
  return {
    query: params.query,
    nonce: params.previousNonce + 1,
    timeIntent: params.timeIntent,
    city: params.city,
    timezone: params.timezone,
  };
}

/**
 * Fire a single search request and normalise both success and failure into
 * the common `{results, nonce, error}` shape so callers don't have to fork.
 */
export async function runSearchRequest(
  key: SearchRequestKey,
): Promise<SearchResourceResult> {
  try {
    const response = await searchEvents({
      query: key.query,
      limit: SEARCH_RESULTS_LIMIT,
      time_intent: key.timeIntent ?? undefined,
      city: key.city ?? undefined,
      timezone: key.timezone ?? undefined,
    });
    return { results: response.events ?? [], nonce: key.nonce, error: null };
  } catch (err) {
    return {
      results: [],
      nonce: key.nonce,
      error: err instanceof Error ? err : new Error(SEARCH_ERROR_MESSAGE),
    };
  }
}
