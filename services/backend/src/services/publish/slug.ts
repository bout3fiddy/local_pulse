/**
 * Canonical event URL builder for the publish path.
 *
 * Delegates to the contract-level `buildEventPath` so publish responses
 * use the exact same slug + city-fallback grammar as the SEO canonical
 * builder. Before WP-08 the publish-side builder applied only
 * `venue_city` (no location fallback), so a row with `venue_city = null`
 * but a parseable `venue_address` received `/events/e/{slug}/` from the
 * publish response while the SEO canonical resolved to
 * `/events/{city-from-address}/e/{slug}/` - split-brain URL.
 */

import { buildEventPath } from "@localpulse/api-contracts";

export interface EventUrlInput {
  readonly posterId: string;
  readonly title: string | null | undefined;
  readonly venue_city: string | null | undefined;
  readonly venue_address?: string | null | undefined;
  readonly venue_name?: string | null | undefined;
}

/**
 * Build the canonical `/events/{city}/e/{title-slug}--{poster_id}/` URL
 * used in the publish response + stored links. When `venue_city` is
 * absent, the city is parsed out of `venue_address` using the shared
 * `resolveCitySlug` fallback; when neither resolves, the path falls
 * back to `/events/e/{event_slug}/`.
 */
export function buildEventUrl(input: EventUrlInput): string {
  return buildEventPath({
    posterId: input.posterId,
    title: input.title,
    venueCity: input.venue_city ?? null,
    venueAddress: input.venue_address ?? null,
    venueName: input.venue_name ?? null,
  });
}
