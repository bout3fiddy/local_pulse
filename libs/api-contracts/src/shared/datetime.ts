/**
 * Datetime contract — single source of truth for every write-side event
 * datetime in Local Pulse.
 *
 * Why offset-bearing ISO-8601 only on the write side:
 *   - Local Pulse renders every event time in the venue-local zone
 *     (default `Europe/Amsterdam`); keeping the offset in the string
 *     preserves the zone intent across backend ↔ frontend ↔ CLI.
 *   - SEO/canonical URLs and zoned day matching (e.g. "today" windows)
 *     depend on the offset being present; a `Z`-suffixed UTC timestamp
 *     loses the venue context and would silently shift day boundaries.
 *   - Rejecting both the `Z` suffix and naive/no-offset strings means we
 *     never accidentally store a non-zoned datetime the UI will then
 *     render as if it were Amsterdam time.
 *
 * The read side (`EventDateTimeRead`) is deliberately permissive: historical
 * rows persisted before this guardrail existed may carry `Z` or naive
 * strings, and we need to be able to deserialize them without erroring.
 * Every new read shape in the contract derives from `EventDateTimeRead`
 * (not from a parallel `z.string()`) so we only loosen the rule in one
 * place and can tighten it again once the historical data is migrated.
 *
 * Accepts (writer):
 *   - `2026-04-16T18:00:00+02:00`
 *   - `2026-04-16T18:00:00-05:30`
 *
 * Rejects (writer):
 *   - `2026-04-16T18:00:00Z`   — no zone info
 *   - `2026-04-16T18:00:00`    — naive
 *   - `2026-04-16T18:00:00.123+02:00` — fractional seconds
 */
import { z } from "zod";

export const DATETIME_AMSTERDAM_REGEX =
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}([+-]\d{2}:\d{2})$/;

/**
 * Unanchored variant — matches the same shape as `DATETIME_AMSTERDAM_REGEX`
 * anywhere inside a longer string. Used by audit rules that probe whether
 * a free-form field (e.g. `lineup_text`) carries an embedded timestamp.
 */
export const DATETIME_AMSTERDAM_REGEX_UNANCHORED =
  /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}([+-]\d{2}:\d{2})/;

/**
 * Parse an offset-bearing ISO datetime string to an epoch-millis number.
 * Returns `null` when `Date.parse` cannot interpret the string. Centralizes
 * the contract that offset-bearing strings parse unambiguously: every
 * value represents the same UTC instant regardless of the host timezone.
 */
export function parseAmsterdamDateTime(value: string): number | null {
  const ms = Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

/**
 * Canonical strict writer datetime.
 *
 * Every newly-persisted event datetime (draft create/save, publish, edit)
 * flows through this schema — either directly or via a derived schema
 * (e.g. `DateRangeSchema`).
 */
export const DateTimeAmsterdam = z
  .string()
  .regex(
    DATETIME_AMSTERDAM_REGEX,
    "datetime must be ISO-8601 with explicit offset (e.g. 2026-04-16T18:00:00+02:00); 'Z' suffix and naive (no offset) strings are rejected",
  );

export type DateTimeAmsterdam = z.infer<typeof DateTimeAmsterdam>;

/**
 * Permissive read-side datetime. Accepts any ISO-8601-ish string shape so
 * historical rows (which predate the write-side guardrail and may be
 * `Z`-suffixed or naive) still deserialize.
 *
 * Expressed as "writer output OR legacy permissive" so tightening the
 * write side (this module) automatically narrows what counts as a
 * "forward-compatible" read value.
 */
export const EventDateTimeRead = z.union([DateTimeAmsterdam, z.string()]);

export type EventDateTimeRead = z.infer<typeof EventDateTimeRead>;
