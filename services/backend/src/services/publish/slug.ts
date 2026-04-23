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

import { buildEventPathFromSearchBlob } from "../seo/url";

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

type SearchBlobSource = {
  readonly unsafe: (
    query: string,
    params: unknown[],
  ) => Promise<unknown>;
};

/**
 * Fetch the existing poster's search_blob slug inputs on the supplied
 * connection and build its canonical event path. Used on the
 * duplicate-detection branch so the 409 response can point callers at
 * the live event.
 *
 * Projects only the four slug fields via `->>` rather than pulling the
 * whole JSONB column — the blob can be multi-KB and this runs inside
 * the publish transaction while the draft row is locked. Returns
 * `null` when the poster row is missing (race or orphan); the 409
 * envelope then omits `event_url` rather than lying about it.
 */
export async function resolveExistingEventUrl(
  conn: SearchBlobSource,
  posterId: string,
): Promise<string | null> {
  const rows = (await conn.unsafe(
    `SELECT search_blob->>'title' AS title,
            search_blob->>'venue_city' AS venue_city,
            search_blob->>'venue_address' AS venue_address,
            search_blob->>'venue_name' AS venue_name
     FROM posters WHERE poster_id = $1`,
    [posterId] as unknown as never[],
  )) as unknown as ReadonlyArray<{
    title: string | null;
    venue_city: string | null;
    venue_address: string | null;
    venue_name: string | null;
  }>;
  const row = rows[0];
  if (!row) return null;
  // Delegate slug construction to the shared SEO builder — it applies
  // `htmlUnescape` + the city-fallback grammar so the 409 `event_url`
  // is byte-equal to the canonical URL served at `/events/.../{slug}`.
  return buildEventPathFromSearchBlob({
    posterId,
    searchBlob: {
      title: row.title,
      venue_city: row.venue_city,
      venue_address: row.venue_address,
      venue_name: row.venue_name,
    },
  });
}
