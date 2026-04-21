/**
 * Event-slug matching utilities.
 *
 * Pure grammar (createSlug, parseEventSlug, normalizeSlugCandidate,
 * isSlugMatch, EventSlugParts) lives in
 * `@localpulse/api-contracts/slugs` and is re-exported here for
 * backward-compatible imports. The only code local to this module is
 * the DB-coupled slug-match predicate `rowMatchesSlug`, which walks a
 * poster row's `search_blob` and compares its title/city against a
 * caller-provided `EventSlugParts + citySlug` pair.
 */

import {
  createSlug,
  isSlugMatch,
  normalizeSlugCandidate,
  parseEventSlug,
  type EventSlugParts,
} from "@localpulse/api-contracts";

import { htmlUnescape } from "./html-unescape";
import { parseJsonField, type SearchBlob } from "./search-blob";

export {
  createSlug,
  isSlugMatch,
  normalizeSlugCandidate,
  parseEventSlug,
  type EventSlugParts,
};

const MIN_CITY_NAME_LENGTH = 2;

function extractCityFromSearchBlob(blob: SearchBlob | null): string | null {
  if (!blob) return null;
  const city = blob.venue_city;
  if (typeof city === "string" && city.trim().length >= MIN_CITY_NAME_LENGTH) {
    return city.trim();
  }
  return null;
}

/**
 * Derive the city slug used in the canonical URL. Prefers `venue_city`,
 * falls back to `venue_address`, then `venue_name`.
 */
function getCitySlugFromSearchBlob(blob: SearchBlob | null): string | null {
  if (!blob) return null;
  for (const key of ["venue_city", "venue_address", "venue_name"]) {
    const v = blob[key];
    if (typeof v === "string" && v.trim().length > 0) {
      const slug = normalizeSlugCandidate(v);
      if (slug) return slug;
    }
  }
  return null;
}

export function rowMatchesSlug(
  row: { search_blob: unknown },
  citySlug: string,
  baseSlug: EventSlugParts | string,
): boolean {
  const parts: EventSlugParts =
    typeof baseSlug === "string"
      ? { base_slug: baseSlug, poster_suffix: null }
      : baseSlug;
  const parsed = parseJsonField(row.search_blob);
  const blob =
    parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as SearchBlob)
      : null;
  const rawTitle = blob ? blob.title : "";
  if (typeof rawTitle !== "string" || rawTitle.length === 0) return false;

  const titleCandidates = Array.from(
    new Set([rawTitle, htmlUnescape(rawTitle)].filter((v) => v.length > 0)),
  );
  const titleMatches = titleCandidates.some((candidate) =>
    isSlugMatch(candidate, parts.base_slug),
  );
  if (!titleMatches) return false;

  const normalizedCity = normalizeSlugCandidate(citySlug);
  if (!normalizedCity) return true;

  const rowCitySlug = getCitySlugFromSearchBlob(blob);
  if (rowCitySlug) return rowCitySlug === normalizedCity;

  const city = extractCityFromSearchBlob(blob);
  if (!city) return false;
  return isSlugMatch(city, normalizedCity);
}
