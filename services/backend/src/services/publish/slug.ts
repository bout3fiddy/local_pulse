/**
 * Canonical event URL builder for the publish path.
 *
 * Inlined here so the publish module does not import the SEO URL service —
 * the SEO module loads runtime settings at import time, coupling the
 * publish path to a live settings environment in tests. The `createSlug`
 * helper from `services/seo/slug.ts` is a pure function, so importing it
 * directly is safe.
 */

import { createSlug } from "../seo/slug";

export interface EventUrlInput {
  readonly posterId: string;
  readonly title: string | null | undefined;
  readonly venue_city: string | null | undefined;
}

/**
 * Build the canonical `/events/{city}/e/{title-slug}--{poster_id}/` URL
 * used in the publish response + stored links. Venue city is optional —
 * when absent we emit `/events/e/{event_slug}/`.
 */
export function buildEventUrl(input: EventUrlInput): string {
  const titleSlug = createSlug((input.title ?? "").trim());
  const eventSlug = titleSlug ? `${titleSlug}--${input.posterId}` : input.posterId;
  const citySlug = createSlug((input.venue_city ?? "").trim()) || null;
  if (citySlug) return `/events/${citySlug}/e/${eventSlug}/`;
  return `/events/e/${eventSlug}/`;
}
