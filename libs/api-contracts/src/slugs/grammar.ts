/**
 * Slug + URL grammar - the single source of truth for event slug/path
 * construction and parsing across backend (publish, SEO, sitemap) and
 * frontend (routing, share URLs).
 *
 * Everything exported here is pure: no DB access, no module-level env
 * reads, no DOM. DB-coupled slug matching (e.g. `rowMatchesSlug`) stays
 * in the backend `event-slug-matcher` module but MUST call these helpers
 * for the grammar pieces.
 *
 * Canonical grammar:
 *   - slug characters: `[\p{L}\p{N}-]` (lowercase, diacritics stripped
 *     when ASCII-dominant, whitespace/underscores/dashes -> `-`)
 *   - max slug length: 50
 *   - event slug: `<title-slug>--<poster_id>` (or bare `<poster_id>` when
 *     the title is empty)
 *   - poster-id separator: `--` (double dash)
 *   - event path with city: `/events/<city-slug>/e/<event-slug>`
 *   - event path without city: `/events/e/<event-slug>` (no trailing
 *     slash: the backend 301s slash variants to the bare path)
 *
 * The `resolveCitySlug` fallback order is:
 *   1. explicit `venue_city`
 *   2. city parsed out of `venue_address` ("Street, City, Country" ->
 *      middle; "Venue, City" -> second when first matches `venueName`)
 *   3. null
 *
 * `venueName` is consumed as a tie-breaker for 2-part locations only;
 * it is NOT a city source on its own (the venue name is rarely a city).
 */

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

export const SLUG_MAX_LENGTH = 50;
export const SLUG_POSTER_SEPARATOR = "--";
export const EVENT_PATH_WITH_CITY_REGEX = /^\/events\/([^/]+)\/e\/([^/]+)\/?$/;
export const EVENT_PATH_NO_CITY_REGEX = /^\/events\/e\/([^/]+)\/?$/;

// Location parsing
const LOCATION_WITH_COUNTRY_PARTS = 3;
const LOCATION_TWO_PARTS = 2;
const POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH = 3;

// Legacy hex-suffix parsing (pre-`--` slug style).
const HEX_ID_LENGTH = 8;
const SLUG_MIN_PARTS = 2;
const SLUG_MIN_PARTS_WITH_COUNTER = 3;
const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Combining Diacritical Marks block (U+0300..U+036F).
const COMBINING_MARKS_RE = /[\u0300-\u036f]/g;
// ASCII range for the "ASCII-dominant" heuristic (U+0000..U+007F).
const NON_ASCII_RE = /[^\u0000-\u007f]/g;
// Whitespace, underscore, hyphen, en-dash (U+2013), em-dash (U+2014).
const SLUG_SEPARATOR_RE = /[\s_\-\u2013\u2014]+/g;
// Keep only letters, numbers, and the internal dash joiner.
const NON_SLUG_CHAR_RE = /[^\p{L}\p{N}-]/gu;
const MULTI_DASH_RE = /-+/g;
const TRIM_DASH_RE = /^-+|-+$/g;

// ---------------------------------------------------------------------------
// createSlug
// ---------------------------------------------------------------------------

/**
 * Convert free-form text into a URL-safe slug.
 *
 * Process:
 *   1. NFC -> lowercase
 *   2. NFKD + diacritic strip. If the resulting ASCII-only string keeps
 *      at least 50% of the original length, use it; otherwise keep the
 *      combining-mark-stripped form (preserves non-Latin scripts).
 *   3. whitespace/underscores/hyphens/en-dashes/em-dashes -> `-`
 *   4. strip any remaining non-`[\p{L}\p{N}-]`
 *   5. collapse `-+` -> `-`, trim leading/trailing `-`
 *   6. truncate to `maxLength`, trim trailing `-` after truncation
 */
export function createSlug(text: string, maxLength: number = SLUG_MAX_LENGTH): string {
  if (!text) return "";
  let t = text.normalize("NFC").toLowerCase();

  const decomposed = t.normalize("NFKD");
  const stripped = decomposed.replace(COMBINING_MARKS_RE, "");
  const asciiAttempt = stripped.replace(NON_ASCII_RE, "");
  if (asciiAttempt.length >= t.length * 0.5) {
    t = asciiAttempt;
  } else {
    t = stripped;
  }

  t = t.replace(SLUG_SEPARATOR_RE, "-");
  t = t.replace(NON_SLUG_CHAR_RE, "");
  t = t.replace(MULTI_DASH_RE, "-");
  t = t.replace(TRIM_DASH_RE, "");

  if (t.length > maxLength) {
    t = t.slice(0, maxLength).replace(/-+$/g, "");
  }
  return t;
}

/** Trim + slugify; returns `""` for `null | undefined | ""`. */
export function normalizeSlugCandidate(value: string | null | undefined): string {
  if (typeof value !== "string") return "";
  return createSlug(value.trim());
}

/** Slug-normalize both sides and compare; `""` never matches. */
export function isSlugMatch(
  value: string | null | undefined,
  expected: string,
): boolean {
  const normalizedExpected = normalizeSlugCandidate(expected);
  if (!normalizedExpected) return false;
  return normalizeSlugCandidate(value) === normalizedExpected;
}

// ---------------------------------------------------------------------------
// City slug helpers
// ---------------------------------------------------------------------------

/**
 * Normalize a raw city candidate before slugging.
 *
 * Drops leading digit tokens (postal codes like "1012") and leading
 * short all-caps prefixes (postal-code letter prefixes like "BD" or
 * the uppercase form of accented letters). Returns the original string
 * if stripping would empty it.
 */
export function normalizeLocationCityCandidate(candidate: string): string {
  const trimmed = candidate.trim();
  if (!trimmed) return candidate;
  let tokens = trimmed.split(/\s+/).filter((t) => t.length > 0);

  while (tokens.length > 0 && /\d/.test(tokens[0]!)) {
    tokens = tokens.slice(1);
  }

  while (
    tokens.length > 1 &&
    /^\p{Lu}+$/u.test(tokens[0]!) &&
    tokens[0]!.length <= POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH
  ) {
    tokens = tokens.slice(1);
  }

  if (tokens.length === 0) return candidate;
  return tokens.join(" ");
}

/**
 * Slugify a city candidate after stripping postal prefixes. Returns
 * `null` for empty or non-string inputs.
 */
export function createCitySlug(candidate: string | null | undefined): string | null {
  if (!candidate) return null;
  const slug = createSlug(normalizeLocationCityCandidate(candidate));
  return slug || null;
}

/** Normalize an existing city slug (e.g. from URL path) for DB lookup. */
export function normalizeCitySlugForLookup(
  citySlug: string | null | undefined,
): string | null {
  if (citySlug === null || citySlug === undefined) return null;
  const normalized = createSlug(citySlug);
  return normalized || null;
}

function isVenueLocationSegment(
  segment: string,
  venueName: string | null | undefined,
): boolean {
  if (!venueName) return false;
  const segmentSlug = createSlug(normalizeLocationCityCandidate(segment.trim()));
  const venueSlug = createSlug(venueName.trim());
  if (!segmentSlug || !venueSlug) return false;
  return segmentSlug === venueSlug;
}

function selectLocationCityCandidate(
  parts: string[],
  venueName: string | null | undefined,
): string {
  if (parts.length >= LOCATION_WITH_COUNTRY_PARTS) {
    return parts[parts.length - 2]!;
  }
  if (
    parts.length === LOCATION_TWO_PARTS &&
    isVenueLocationSegment(parts[0]!, venueName)
  ) {
    return parts[1]!;
  }
  return parts[0]!;
}

function citySlugFromLocation(
  location: string | null | undefined,
  venueName: string | null | undefined,
): string | null {
  if (typeof location !== "string" || !location.trim()) return null;
  const parts = location
    .split(",")
    .map((p) => p.trim())
    .filter((p) => p.length > 0);
  if (parts.length === 0) return null;
  const candidate = selectLocationCityCandidate(parts, venueName);
  return createCitySlug(candidate);
}

export interface ResolveCitySlugInput {
  readonly explicitCity?: string | null;
  readonly location?: string | null;
  readonly venueName?: string | null;
}

/**
 * Resolve a city slug using the canonical fallback order:
 *
 *   1. `explicitCity` - when present and non-empty (after trim).
 *   2. `location` parsed into comma-separated parts - middle segment for
 *      3+ parts (Street, City, Country); second segment for 2 parts if
 *      the first matches `venueName`; otherwise first segment.
 *   3. `null`.
 */
export function resolveCitySlug(input: ResolveCitySlugInput): string | null {
  const { explicitCity, location, venueName } = input;
  if (typeof explicitCity === "string" && explicitCity.trim()) {
    const slug = createCitySlug(explicitCity.trim());
    if (slug) return slug;
  }
  return citySlugFromLocation(location, venueName);
}

// ---------------------------------------------------------------------------
// Event slug + path builders
// ---------------------------------------------------------------------------

/**
 * Build the event slug: `<title-slug>--<poster_id>` or bare `<poster_id>`
 * when the title is empty.
 */
export function buildEventSlug(
  title: string | null | undefined,
  posterId: string,
): string {
  const titleSlug = createSlug((title ?? "").trim());
  if (!titleSlug) return posterId;
  return `${titleSlug}${SLUG_POSTER_SEPARATOR}${posterId}`;
}

export interface BuildEventPathInput {
  readonly posterId: string;
  readonly title: string | null | undefined;
  readonly venueCity?: string | null;
  readonly venueAddress?: string | null;
  readonly venueName?: string | null;
}

/**
 * Build the full canonical event path.
 *
 * Runs the same city-slug fallback as SEO (`venueCity` -> parsed
 * `venueAddress` -> null) so publish response URLs and SEO canonicals
 * are byte-equal for identical input.
 */
export function buildEventPath(input: BuildEventPathInput): string {
  const citySlug = resolveCitySlug({
    explicitCity: input.venueCity ?? null,
    location: input.venueAddress ?? null,
    venueName: input.venueName ?? null,
  });
  const eventSlug = buildEventSlug(input.title, input.posterId);
  return joinEventPath({ citySlug, eventSlug });
}

/**
 * Low-level path joiner used by call sites that have already resolved
 * the city + event slug independently (e.g. frontend router).
 */
export function joinEventPath(args: {
  citySlug: string | null;
  eventSlug: string;
}): string {
  const { citySlug, eventSlug } = args;
  if (citySlug) return `/events/${citySlug}/e/${eventSlug}`;
  return `/events/e/${eventSlug}`;
}

// ---------------------------------------------------------------------------
// parseEventSlug - consumes backend-produced slugs
// ---------------------------------------------------------------------------

export interface EventSlugParts {
  readonly base_slug: string;
  readonly poster_suffix: string | null;
}

function isHexSuffix(value: string): boolean {
  if (value.length !== HEX_ID_LENGTH) return false;
  return /^[0-9a-f]+$/i.test(value);
}

function isUuid(value: string): boolean {
  return UUID_RE.test(value);
}

/**
 * Parse an event slug into `{ base_slug, poster_suffix }`.
 *
 * Handles three formats in order:
 *   1. `<title-slug>--<uuid>` (current format written by `buildEventSlug`)
 *   2. `<title-slug>-<hex8>-<counter>` (legacy)
 *   3. `<title-slug>-<hex8>` (legacy)
 *
 * Everything else is returned as-is with `poster_suffix: null`.
 */
export function parseEventSlug(eventSlug: string): EventSlugParts {
  let base = eventSlug;
  let suffix: string | null = null;

  if (eventSlug.includes(SLUG_POSTER_SEPARATOR)) {
    const idx = eventSlug.lastIndexOf(SLUG_POSTER_SEPARATOR);
    const candidate = eventSlug.slice(idx + SLUG_POSTER_SEPARATOR.length);
    if (isUuid(candidate)) {
      return {
        base_slug: eventSlug.slice(0, idx),
        poster_suffix: candidate,
      };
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

/**
 * Extract the poster-id tail from an event slug. Returns the slug
 * unchanged when no `--` separator is present (which is itself a valid
 * bare poster-id slug).
 */
export function getPosterIdFromSlug(slug: string): string | null {
  if (!slug) return null;
  const separatorIndex = slug.lastIndexOf(SLUG_POSTER_SEPARATOR);
  const posterId =
    separatorIndex === -1
      ? slug
      : slug.slice(separatorIndex + SLUG_POSTER_SEPARATOR.length);
  if (!posterId) return null;
  return posterId;
}
