/**
 * Structured metadata dedupe.
 *
 * GUARDRAIL: `CANDIDATE_QUERY_SQL` must not drift — any SQL change shifts
 * existing dedupe outcomes and causes silent divergences.
 *
 * `DuplicateMatch` is inlined here intentionally — it never travels
 * outside this module, so a shared types file would just add indirection.
 */

import type { Sql, TransactionSql } from "postgres";

// ---------------------------------------------------------------------------
// Types (`DuplicateMatch`, `DedupeCandidate`, `DedupeInput`)
// ---------------------------------------------------------------------------

/** Single-field type that stays within dedupe — see file header. */
export interface DuplicateMatch {
  readonly poster_id: string;
  readonly similarity: number;
}

/** Normalized dedupe inputs used by the SQL candidate search. */
export interface DedupeInput {
  readonly event_title: string | null;
  readonly event_datetime: Date | null;
  readonly venue_name: string | null;
  readonly venue_city: string | null;
  readonly location_hint: string | null;
  readonly urls: readonly string[];
  /** Normalized incoming ticketing URL (lowercase, trimmed). Carried
   * separately from `urls[]` so SQL can detect the "both rows have a
   * ticketing_url and they differ" hard split — siblings of a
   * multi-night run with separate `?event=<uuid>` URLs. */
  readonly ticketing_url: string | null;
}

/** Typed projection of SQL candidate similarity fields. */
export interface DedupeCandidate {
  readonly poster_id: string;
  readonly title_similarity: number;
  readonly venue_similarity: number;
  readonly city_similarity: number;
  readonly location_similarity: number;
  readonly url_exact_match: number;
  readonly datetime_distance_hours: number | null;
  /** True when the candidate row has no venue_name recorded (legacy rows
   * ingested before venue resolution was required). Callers skip the
   * venue component in scoring in this case — otherwise a present-vs-null
   * venue mismatch drags the score below threshold and two rows that are
   * the same event get shipped as distinct. */
  readonly candidate_venue_missing: boolean;
  /** True when either title is a string prefix of the other (case + accent
   * insensitive). Exists to catch "Cocobolo" vs "Cocobolo — Shooting From
   * the Hip" where pg_trgm similarity is diluted by a long suffix. Only
   * applied to scoring when candidate_venue_missing is also true, so the
   * legacy-row dedupe path has a strong title signal to lean on. */
  readonly title_prefix_match: boolean;
  /** Both rows carry a ticketing_url and the two differ. Hard
   * "different events" signal — the score returns 0. */
  readonly ticketing_url_differs: boolean;
}

/** Ingestion metadata used to derive `DedupeInput`. */
export interface IngestionMetadataLike {
  readonly user_provided_urls?: readonly string[] | null;
  readonly ticketing_url?: string | null;
  readonly event_title?: string | null;
  readonly event_datetime?: Date | string | null;
  readonly venue_name?: string | null;
  readonly venue_city?: string | null;
  readonly location_hint?: string | null;
}

// ---------------------------------------------------------------------------
// Thresholds (port module-level constants)
// ---------------------------------------------------------------------------

export const DEDUP_URL_EXACT_MATCH_SCORE = 0.95;
// Same title + same venue = same event series; multi-night runs of a
// play / festival merge under the existing slug. Datetime stays in
// the candidate query for windowing but is not a score component.
export const DEDUP_TITLE_COMPONENT_WEIGHT = 0.5;
export const DEDUP_VENUE_COMPONENT_WEIGHT = 0.35;
export const DEDUP_CITY_COMPONENT_WEIGHT = 0.15;
export const DEDUP_MIN_STRUCTURED_SIGNALS_FOR_STRONG_MATCH = 2;
export const DEDUP_SINGLE_SIGNAL_MAX_SCORE = 0.79;

// ---------------------------------------------------------------------------
// CANDIDATE_QUERY_SQL — do not modify without re-validating dedupe outcomes
// ---------------------------------------------------------------------------

export const CANDIDATE_QUERY_SQL = `
    SELECT
        p.poster_id,
        e.event_datetime,
        CASE
            WHEN $1::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(e.title), '')),
                public.immutable_unaccent($1::text)
            )
        END AS title_similarity,
        CASE
            WHEN $2::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_name'), '')),
                public.immutable_unaccent($2::text)
            )
        END AS venue_similarity,
        CASE
            WHEN $3::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_city'), '')),
                public.immutable_unaccent($3::text)
            )
        END AS city_similarity,
        CASE
            WHEN $4::text IS NULL THEN 0.0
            ELSE similarity(
                public.immutable_unaccent(COALESCE(LOWER(p.location_hint), '')),
                public.immutable_unaccent($4::text)
            )
        END AS location_similarity,
        CASE
            WHEN cardinality($5::text[]) > 0
             AND (
                LOWER(COALESCE(e.event_page_url, '')) = ANY($5::text[])
                OR LOWER(COALESCE(p.ticketing_url, '')) = ANY($5::text[])
                OR EXISTS (
                    SELECT 1
                    FROM unnest(COALESCE(p.user_provided_urls, ARRAY[]::text[])) AS item(url)
                    WHERE LOWER(item.url) = ANY($5::text[])
                )
             )
            THEN 1.0
            ELSE 0.0
        END AS url_exact_match,
        CASE
            WHEN $6::timestamptz IS NULL OR e.event_datetime IS NULL
            THEN NULL
            ELSE ABS(EXTRACT(EPOCH FROM (e.event_datetime - $6::timestamptz)) / 3600.0)
        END AS datetime_distance_hours,
        (COALESCE(TRIM(p.search_blob->>'venue_name'), '') = '') AS candidate_venue_missing,
        -- Title-prefix match: either title is a prefix of the other. Cheap
        -- shield against "Cocobolo" vs "Cocobolo — Shooting From the Hip"
        -- where pg_trgm similarity is diluted by the longer suffix. Only
        -- consulted by scoring when the candidate row has a NULL venue
        -- (legacy gap) — otherwise the existing weighted mix still rules.
        -- starts_with treats the prefix as literal text; using
        -- LIKE ... || '%' here would let % and _ inside real titles
        -- (e.g. "100% Hardcore", "A_B Night") act as wildcards and
        -- flag unrelated rows as duplicates.
        CASE
            WHEN $1::text IS NULL OR COALESCE(LOWER(e.title), '') = '' THEN FALSE
            WHEN starts_with(public.immutable_unaccent(LOWER(e.title)), public.immutable_unaccent(LOWER($1))) THEN TRUE
            WHEN starts_with(public.immutable_unaccent(LOWER($1)), public.immutable_unaccent(LOWER(e.title))) THEN TRUE
            ELSE FALSE
        END AS title_prefix_match,
        -- Both rows have a ticketing URL and the two differ →
        -- "different events" signal. Falls through to the score blend
        -- when either side is missing one.
        CASE
            WHEN $9::text IS NULL THEN FALSE
            WHEN p.ticketing_url IS NULL OR TRIM(p.ticketing_url) = '' THEN FALSE
            WHEN LOWER(TRIM(p.ticketing_url)) = $9::text THEN FALSE
            ELSE TRUE
        END AS ticketing_url_differs
    FROM events e
    JOIN posters p ON p.poster_id = e.poster_id
    WHERE p.published = TRUE
      AND p.status <> 'failed'
      AND (
            (
                $1::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(e.title), ''))
                    % public.immutable_unaccent($1::text)
            )
            OR (
                $2::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_name'), ''))
                    % public.immutable_unaccent($2::text)
            )
            OR (
                $3::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_city'), ''))
                    % public.immutable_unaccent($3::text)
            )
            OR (
                $4::text IS NOT NULL
                AND public.immutable_unaccent(COALESCE(LOWER(p.location_hint), ''))
                    % public.immutable_unaccent($4::text)
            )
            OR (
                cardinality($5::text[]) > 0
                AND (
                    LOWER(COALESCE(e.event_page_url, '')) = ANY($5::text[])
                    OR LOWER(COALESCE(p.ticketing_url, '')) = ANY($5::text[])
                    OR EXISTS (
                        SELECT 1
                        FROM unnest(COALESCE(p.user_provided_urls, ARRAY[]::text[])) AS item(url)
                        WHERE LOWER(item.url) = ANY($5::text[])
                    )
                )
            )
      )
      AND (
            $6::timestamptz IS NULL
            OR e.event_datetime IS NULL
            OR e.event_datetime BETWEEN
                ($6::timestamptz - make_interval(hours => $7::int))
                AND
                ($6::timestamptz + make_interval(hours => $7::int))
      )
    ORDER BY
        url_exact_match DESC,
        title_similarity DESC,
        venue_similarity DESC,
        e.updated_at DESC
    LIMIT $8
`;

// ---------------------------------------------------------------------------
// Normalizers (port module-level helpers)
// ---------------------------------------------------------------------------

function normalizeText(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  const normalized = value.trim().split(/\s+/).join(" ").toLowerCase();
  return normalized.length > 0 ? normalized : null;
}

function normalizeDatetime(value: Date | string | null | undefined): Date | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) {
    return Number.isFinite(value.getTime()) ? value : null;
  }
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime()) ? parsed : null;
}

function normalizeUrls(metadata: IngestionMetadataLike): string[] {
  const seen = new Set<string>();
  if (metadata.ticketing_url) {
    const v = String(metadata.ticketing_url).trim().toLowerCase();
    if (v) seen.add(v);
  }
  for (const raw of metadata.user_provided_urls ?? []) {
    const v = String(raw).trim().toLowerCase();
    if (v) seen.add(v);
  }
  return [...seen].sort();
}

export function buildDedupeInput(metadata: IngestionMetadataLike): DedupeInput {
  const rawTicketing = metadata.ticketing_url
    ? String(metadata.ticketing_url).trim().toLowerCase()
    : "";
  return {
    event_title: normalizeText(metadata.event_title ?? null),
    event_datetime: normalizeDatetime(metadata.event_datetime ?? null),
    venue_name: normalizeText(metadata.venue_name ?? null),
    venue_city: normalizeText(metadata.venue_city ?? null),
    location_hint: normalizeText(metadata.location_hint ?? null),
    urls: normalizeUrls(metadata),
    ticketing_url: rawTicketing || null,
  };
}

export function hasDedupeSignals(input: DedupeInput): boolean {
  return Boolean(
    input.event_title ||
      input.event_datetime ||
      input.venue_name ||
      input.venue_city ||
      input.location_hint ||
      input.urls.length > 0,
  );
}

// ---------------------------------------------------------------------------
// Scoring (port `_compute_candidate_score`)
// ---------------------------------------------------------------------------

function toFloat(value: unknown): number {
  if (value === null || value === undefined) return 0.0;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0.0;
}

export function candidateFromRow(row: Record<string, unknown>): DedupeCandidate {
  const raw = row["datetime_distance_hours"];
  const datetimeDistanceHours =
    raw === null || raw === undefined ? null : toFloat(raw);
  return {
    poster_id: String(row["poster_id"] ?? ""),
    title_similarity: toFloat(row["title_similarity"]),
    venue_similarity: toFloat(row["venue_similarity"]),
    city_similarity: toFloat(row["city_similarity"]),
    location_similarity: toFloat(row["location_similarity"]),
    url_exact_match: toFloat(row["url_exact_match"]),
    datetime_distance_hours: datetimeDistanceHours,
    candidate_venue_missing: Boolean(row["candidate_venue_missing"]),
    title_prefix_match: Boolean(row["title_prefix_match"]),
    ticketing_url_differs: Boolean(row["ticketing_url_differs"]),
  };
}

export function computeCandidateScore(args: {
  candidate: DedupeCandidate;
  input: DedupeInput;
  dateWindowHours: number;
}): number {
  const components: [number, number][] = [];
  const { candidate, input } = args;

  // Both rows carry a ticketing URL and the two differ →
  // structurally distinct events; disqualify outright. When either
  // side is missing a URL, fall through to the title/venue blend.
  if (candidate.ticketing_url_differs) return 0.0;

  if (input.event_title !== null) {
    // When the candidate row has no venue_name and the titles share a
    // prefix, pg_trgm's similarity is diluted by the longer suffix — treat
    // title as a strong match instead of the raw similarity. This is the
    // specific Cocobolo regression path; it never fires when the candidate
    // has a venue_name (the normal weighted score already handles that).
    const effectiveTitleSim =
      candidate.title_prefix_match && candidate.candidate_venue_missing
        ? Math.max(candidate.title_similarity, 0.95)
        : candidate.title_similarity;
    components.push([DEDUP_TITLE_COMPONENT_WEIGHT, Math.min(effectiveTitleSim, 1.0)]);
  }
  // Skip the venue component when the candidate row has no venue_name
  // recorded — legacy rows ingested before venue resolution would
  // otherwise drag the score down with a 0.0 venue_similarity and block
  // legitimate dedupe matches. Title + city + datetime alignment carries
  // the match in that case. We still include the component when the
  // candidate HAS a venue and the trigram score is low, because that IS
  // a real mismatch signal.
  const skipVenue =
    candidate.candidate_venue_missing && input.venue_name !== null;
  if ((input.venue_name !== null || input.location_hint !== null) && !skipVenue) {
    components.push([
      DEDUP_VENUE_COMPONENT_WEIGHT,
      Math.min(
        Math.max(candidate.venue_similarity, candidate.location_similarity),
        1.0,
      ),
    ]);
  }
  if (input.venue_city !== null) {
    components.push([
      DEDUP_CITY_COMPONENT_WEIGHT,
      Math.min(candidate.city_similarity, 1.0),
    ]);
  }

  let metadataScore = 0.0;
  if (components.length > 0) {
    let weighted = 0;
    let totalWeight = 0;
    for (const [w, c] of components) {
      weighted += w * c;
      totalWeight += w;
    }
    if (totalWeight > 0) metadataScore = weighted / totalWeight;
  }

  if (candidate.url_exact_match >= 1.0) {
    return Math.max(metadataScore, DEDUP_URL_EXACT_MATCH_SCORE);
  }
  if (components.length < DEDUP_MIN_STRUCTURED_SIGNALS_FOR_STRONG_MATCH) {
    return Math.min(metadataScore, DEDUP_SINGLE_SIGNAL_MAX_SCORE);
  }
  return Math.min(metadataScore, 1.0);
}

// ---------------------------------------------------------------------------
// Candidate fetch + best-match
// ---------------------------------------------------------------------------

export type DedupeSql = Sql | TransactionSql;

export interface DedupeOptions {
  readonly strongMatchThreshold: number;
  readonly maxCandidates: number;
  readonly dateWindowHours: number;
}

/**
 * Execute the dedupe candidate search on the provided connection and
 * return the best-scoring match above the strong-match threshold. Returns
 * `null` when there are no signals, no candidates, or no score clears the
 * threshold.
 */
export async function findDuplicate(
  conn: DedupeSql,
  candidate: IngestionMetadataLike,
  opts: DedupeOptions,
): Promise<DuplicateMatch | null> {
  const input = buildDedupeInput(candidate);
  if (!hasDedupeSignals(input)) return null;

  const params: unknown[] = [
    input.event_title,
    input.venue_name,
    input.venue_city,
    input.location_hint,
    input.urls as string[],
    input.event_datetime,
    Math.trunc(opts.dateWindowHours),
    Math.trunc(opts.maxCandidates),
    input.ticketing_url,
  ];
  const rows = (await conn.unsafe(
    CANDIDATE_QUERY_SQL,
    params as unknown as never[],
  )) as unknown as Record<string, unknown>[];
  if (rows.length === 0) return null;

  let best: DuplicateMatch | null = null;
  let bestScore = 0.0;
  for (const row of rows) {
    const cand = candidateFromRow(row);
    const score = computeCandidateScore({
      candidate: cand,
      input,
      dateWindowHours: opts.dateWindowHours,
    });
    if (score > bestScore) {
      bestScore = score;
      best = { poster_id: cand.poster_id, similarity: score };
    }
  }

  if (!best) return null;
  if (bestScore < opts.strongMatchThreshold) return null;
  return best;
}
