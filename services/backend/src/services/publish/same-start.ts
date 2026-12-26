/**
 * Same-start dedupe: compares an event with others that begin at the same
 * moment. Runs before the weighted blend in `dedupe.ts`, whose
 * `ticketing_url_differs` veto would otherwise split one event listed via
 * its venue page and again via its ticket shop.
 *
 * Pure text comparison, no venue or language lists (see root AGENTS.md).
 */

import type { DedupeSql } from "./dedupe";

export interface SameStartEvent {
  readonly poster_id: string;
  readonly title: string | null;
  readonly venue_name: string | null;
  readonly venue_city: string | null;
  readonly ticketing_url: string | null;
}

/** `duplicate` blocks a publish; `review` only warns. */
export type SameStartVerdict = "duplicate" | "review" | "distinct";

export interface SameStartResult {
  readonly duplicate: SameStartEvent | null;
  readonly review: readonly SameStartEvent[];
}

const REVIEW_TITLE_SIMILARITY = 0.35;
const REVIEW_SHARED_LEADING_WORDS = 3;
const TRACKING_PARAM = /^(utm_.*|_ga.*|_gl|fbclid|gclid|mc_[ce]id|igshid)$/i;

/** Lowercase, strip accents and punctuation, collapse whitespace. */
export function foldText(value: string | null | undefined): string {
  return (value ?? "")
    .normalize("NFKD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

/** Drop the parts of a link that do not change what it points at. */
export function canonicalUrl(value: string | null | undefined): string | null {
  const raw = value?.trim();
  if (!raw) return null;
  try {
    const url = new URL(raw);
    const params = [...url.searchParams]
      .filter(([key]) => !TRACKING_PARAM.test(key))
      .map(([key, val]) => `${key}=${val}`)
      .sort();
    const host = url.host.replace(/^www\./, "");
    const path = url.pathname.replace(/\/+$/, "");
    return `${host}${path}${params.length > 0 ? `?${params.join("&")}` : ""}`.toLowerCase();
  } catch {
    return raw.toLowerCase();
  }
}

function words(folded: string): string[] {
  return folded.length > 0 ? folded.split(" ") : [];
}

/** True when every word of the shorter text appears in the longer one. */
function contains(a: string, b: string): boolean {
  const [short, long] = [words(a), words(b)].sort((x, y) => x.length - y.length);
  if (!short || !long || short.length === 0) return false;
  const set = new Set(long);
  return short.every((word) => set.has(word));
}

function trigrams(folded: string): Set<string> {
  const out = new Set<string>();
  for (const word of words(folded)) {
    const padded = `  ${word} `;
    for (let i = 0; i + 3 <= padded.length; i++) out.add(padded.slice(i, i + 3));
  }
  return out;
}

/** Same measure as pg_trgm's `similarity()`. */
function similarity(a: string, b: string): number {
  const x = trigrams(a);
  const y = trigrams(b);
  let shared = 0;
  for (const gram of x) if (y.has(gram)) shared++;
  const total = x.size + y.size - shared;
  return total > 0 ? shared / total : 0;
}

/** "Session 4+" and "Session 6+" are different events, however alike. */
function numbersConflict(a: string, b: string): boolean {
  const pick = (text: string) =>
    words(text).filter((word) => /\p{N}/u.test(word)).sort().join(" ");
  const x = pick(a);
  const y = pick(b);
  return x !== "" && y !== "" && x !== y;
}

function sharedLeadingWords(a: string, b: string): number {
  const x = words(a);
  const y = words(b);
  let n = 0;
  while (n < x.length && n < y.length && x[n] === y[n]) n++;
  return n;
}

/** Compare two events already known to start at the same moment. */
export function compareSameStart(
  a: Omit<SameStartEvent, "poster_id">,
  b: Omit<SameStartEvent, "poster_id">,
): SameStartVerdict {
  const titleA = foldText(a.title);
  const titleB = foldText(b.title);
  if (!titleA || !titleB) return "distinct";

  const cityA = foldText(a.venue_city);
  const cityB = foldText(b.venue_city);
  if (cityA && cityB && cityA !== cityB) return "distinct";

  const sameTitle = titleA === titleB;
  const venueA = foldText(a.venue_name);
  const venueB = foldText(b.venue_name);
  if (!venueA || !venueB || !contains(venueA, venueB)) {
    return sameTitle ? "review" : "distinct";
  }
  if (sameTitle) return "duplicate";
  if (numbersConflict(titleA, titleB)) return "distinct";

  const linkA = canonicalUrl(a.ticketing_url);
  const sameLink = linkA !== null && linkA === canonicalUrl(b.ticketing_url);
  const titleContained = contains(titleA, titleB);
  if (sameLink && titleContained) return "duplicate";
  if (
    sameLink ||
    titleContained ||
    sharedLeadingWords(titleA, titleB) >= REVIEW_SHARED_LEADING_WORDS ||
    similarity(titleA, titleB) >= REVIEW_TITLE_SIMILARITY
  ) {
    return "review";
  }
  return "distinct";
}

export const SAME_START_QUERY_SQL = `
    SELECT
        p.poster_id,
        e.title,
        p.search_blob->>'venue_name' AS venue_name,
        p.search_blob->>'venue_city' AS venue_city,
        p.ticketing_url
    FROM posters p
    JOIN events e ON e.poster_id = p.poster_id
    WHERE p.published = TRUE
      AND p.status <> 'failed'
      AND e.event_datetime >= $1::timestamptz - interval '1 minute'
      AND e.event_datetime <= $1::timestamptz + interval '1 minute'
    ORDER BY e.updated_at DESC
`;

/** Arbitrary, stable; differs from the migration runner's lock key. */
const PUBLISH_LOCK_KEY = "4820917355120463";

/**
 * Let one publish at a time through dedupe + insert, so two simultaneous
 * publishes of one event cannot both find nothing. Held to commit.
 */
export async function lockPublishes(conn: DedupeSql): Promise<void> {
  await conn.unsafe(`SELECT pg_advisory_xact_lock($1::bigint)`, [
    PUBLISH_LOCK_KEY,
  ] as unknown as never[]);
}

export async function findSameStart(
  conn: DedupeSql,
  event: Omit<SameStartEvent, "poster_id"> & { readonly start: string | null },
): Promise<SameStartResult> {
  const start = event.start ? new Date(event.start) : null;
  if (!start || !Number.isFinite(start.getTime())) return { duplicate: null, review: [] };
  const rows = (await conn.unsafe(SAME_START_QUERY_SQL, [
    start,
  ] as unknown as never[])) as unknown as SameStartEvent[];

  const review: SameStartEvent[] = [];
  for (const row of rows) {
    const verdict = compareSameStart(event, row);
    if (verdict === "duplicate") return { duplicate: row, review: [] };
    if (verdict === "review") review.push(row);
  }
  return { duplicate: null, review };
}
