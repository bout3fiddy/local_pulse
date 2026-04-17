/**
 * Datetime contract — offset-bearing ISO-8601 strings only.
 *
 * Why this shape:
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
 * Accepts: `2026-04-16T18:00:00+02:00`, `2026-04-16T18:00:00-05:30`.
 * Rejects: `2026-04-16T18:00:00Z`, `2026-04-16T18:00:00`, missing seconds.
 */
import { z } from "zod";

export const DATETIME_AMSTERDAM_REGEX =
  /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}([+-]\d{2}:\d{2})$/;

export const DateTimeAmsterdam = z
  .string()
  .regex(
    DATETIME_AMSTERDAM_REGEX,
    "datetime must be ISO-8601 with explicit offset (e.g. 2026-04-16T18:00:00+02:00); 'Z' suffix is rejected",
  );

export type DateTimeAmsterdam = z.infer<typeof DateTimeAmsterdam>;
