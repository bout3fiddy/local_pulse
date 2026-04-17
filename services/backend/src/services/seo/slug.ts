/**
 * Slug service — URL-friendly slug generation + parsing.
 *
 * Port of `src/local_pulse/public_runtime/services/slug_service.py`.
 * The canonical implementation lives in
 * `services/events/event-slug-matcher.ts` (shared with WP-05's row-match
 * predicate). This module is the SEO-surface facade so route code imports
 * `services/seo/slug` the same way Python imports `slug_service`.
 */

export {
  createSlug,
  normalizeSlugCandidate,
  isSlugMatch,
  parseEventSlug,
  type EventSlugParts,
} from "../events/event-slug-matcher";
