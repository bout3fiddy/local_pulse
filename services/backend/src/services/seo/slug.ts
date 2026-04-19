/**
 * Slug service — URL-friendly slug generation + parsing.
 *
 * The canonical implementation lives in
 * `services/events/event-slug-matcher.ts`. This module is the SEO-surface
 * facade so route code imports `services/seo/slug`.
 */

export {
  createSlug,
  normalizeSlugCandidate,
  isSlugMatch,
  parseEventSlug,
  type EventSlugParts,
} from "../events/event-slug-matcher";
