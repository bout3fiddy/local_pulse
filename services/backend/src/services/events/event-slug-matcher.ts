/**
 * Event-slug matching utilities. Port of
 * `src/local_pulse/public_runtime/utils/event_slug_matcher.py` +
 * the narrow slice of `services/slug_service.py` we need for lookup.
 *
 * The slug-match predicate compares a row's title/city against a
 * caller-provided slug pair. Normalization uses NFD decomposition +
 * diacritic stripping so the TS implementation lines up with Python's
 * `create_slug` for ASCII-dominant inputs. Non-Latin-script titles fall
 * back to a trimmed lowercased copy (identical to the Python fallback).
 */

import { htmlUnescape } from "./html-unescape";
import { parseJsonField, type SearchBlob } from "./search-blob";

import { UUID_RE } from "../../shared/uuid";

const HEX_ID_LENGTH = 8;
const SLUG_MIN_PARTS = 2;
const SLUG_MIN_PARTS_WITH_COUNTER = 3;
const MIN_CITY_NAME_LENGTH = 2;

export interface EventSlugParts {
  base_slug: string;
  poster_suffix: string | null;
}

function isHexSuffix(value: string): boolean {
  if (value.length !== HEX_ID_LENGTH) return false;
  return /^[0-9a-f]+$/i.test(value);
}

function isUuid(value: string): boolean {
  return UUID_RE.test(value);
}

export function parseEventSlug(eventSlug: string): EventSlugParts {
  let base = eventSlug;
  let suffix: string | null = null;

  if (eventSlug.includes("--")) {
    const idx = eventSlug.lastIndexOf("--");
    const candidate = eventSlug.slice(idx + 2);
    if (isUuid(candidate)) {
      return { base_slug: eventSlug.slice(0, idx), poster_suffix: candidate };
    }
  }

  if (!eventSlug.includes("-")) {
    return { base_slug: base, poster_suffix: suffix };
  }

  const parts = eventSlug.split("-");
  if (parts.length >= SLUG_MIN_PARTS_WITH_COUNTER) {
    const last = parts[parts.length - 1];
    const previous = parts[parts.length - 2];
    if (last && /^\d+$/.test(last) && previous && isHexSuffix(previous)) {
      return {
        base_slug: parts.slice(0, -2).join("-"),
        poster_suffix: previous,
      };
    }
  }
  if (parts.length >= SLUG_MIN_PARTS) {
    const last = parts[parts.length - 1];
    if (last && isHexSuffix(last)) {
      suffix = last;
      base = parts.slice(0, -1).join("-");
    }
  }
  return { base_slug: base, poster_suffix: suffix };
}

export function createSlug(text: string, maxLength = 50): string {
  if (!text) return "";
  let t = text.normalize("NFC").toLowerCase();
  // Strip diacritics for ASCII-dominant inputs (é → e, ü → u).
  const decomposed = t.normalize("NFKD");
  const stripped = decomposed.replace(/[\u0300-\u036f]/g, "");
  const asciiAttempt = stripped.replace(/[^\u0000-\u007f]/g, "");
  if (asciiAttempt.length >= t.length * 0.5) {
    t = asciiAttempt;
  } else {
    t = stripped;
  }
  t = t.replace(/[\s_\-–—]+/g, "-");
  t = t.replace(/[^\p{L}\p{N}-]/gu, "");
  t = t.replace(/-+/g, "-");
  t = t.replace(/^-+|-+$/g, "");
  if (t.length > maxLength) t = t.slice(0, maxLength).replace(/-+$/g, "");
  return t;
}

export function normalizeSlugCandidate(value: string | null | undefined): string {
  if (typeof value !== "string") return "";
  return createSlug(value.trim());
}

export function isSlugMatch(
  value: string | null | undefined,
  expected: string,
): boolean {
  const normalizedExpected = normalizeSlugCandidate(expected);
  if (!normalizedExpected) return false;
  return normalizeSlugCandidate(value) === normalizedExpected;
}

function extractCityFromSearchBlob(blob: SearchBlob | null): string | null {
  if (!blob) return null;
  const city = blob.venue_city;
  if (typeof city === "string" && city.trim().length >= MIN_CITY_NAME_LENGTH) {
    return city.trim();
  }
  return null;
}

/**
 * Derive the city slug used in the canonical URL. The Python side
 * prefers `venue_city`, falls back to `venue_address`, then `venue_name`.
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
