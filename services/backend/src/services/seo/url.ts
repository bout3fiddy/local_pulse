/**
 * Canonical SEO URL construction.
 *
 * Thin wrapper over the contract-level slug grammar
 * (`@localpulse/api-contracts/slugs`). The contracts module owns the
 * grammar (slug char class, city fallback, path joiner); this module
 * stitches it onto the `EventDetail` / `SearchBlob` shapes the backend
 * actually handles, plus absolute-URL helpers.
 *
 * Two primary entry points:
 *   - `buildEventPathFromDetail(detail)`         - used by route handlers
 *     to canonicalize a resolved event's URL.
 *   - `buildEventPathFromSearchBlob({ poster_id, search_blob })` -
 *     used by the sitemap + search surfaces (they have only the raw
 *     search blob).
 */

import {
  buildEventPath as buildCanonicalEventPath,
  buildEventSlug,
  createCitySlug,
  joinEventPath,
  normalizeCitySlugForLookup,
  resolveCitySlug,
  type EventDetail,
} from "@localpulse/api-contracts";

import { htmlUnescape } from "../events/html-unescape";

// Re-export the grammar pieces callers previously imported from this
// module so no backend caller has to churn. The legacy `buildEventPath`
// export was the low-level `{ citySlug, eventSlug }` joiner, which is
// now exposed as `joinEventPath` in the contracts module.
export {
  buildEventSlug,
  createCitySlug,
  normalizeCitySlugForLookup,
  resolveCitySlug,
};

/**
 * Legacy low-level path joiner: `{ citySlug, eventSlug } -> path`.
 *
 * Kept as a named export for the url.test.ts contract. New callers
 * should prefer `buildEventPathFromDetail` / `buildEventPathFromSearchBlob`
 * (they apply the full city-fallback grammar).
 */
export function buildEventPath(args: {
  citySlug: string | null;
  eventSlug: string;
}): string {
  return joinEventPath(args);
}

/**
 * Build the canonical `/events/{city}/e/{slug}/` path for a resolved
 * `EventDetail`. Uses `venue_city` as the primary city source and
 * `venue_name` as the 2-part-location tie-breaker.
 */
export function buildEventPathFromDetail(detail: EventDetail): string {
  return buildCanonicalEventPath({
    posterId: detail.poster.poster_id,
    title: detail.event.title,
    venueCity: detail.venue_city,
    venueName: detail.venue_name,
  });
}

/**
 * Build the canonical path from a raw `search_blob` (sitemap + search
 * surfaces). Applies the same city fallback as the publish-side builder
 * so the publish response URL and the SEO canonical are byte-equal.
 */
export function buildEventPathFromSearchBlob(args: {
  posterId: string;
  searchBlob: Record<string, unknown> | null;
}): string {
  const blob = args.searchBlob;
  let title: string | null = null;
  let explicitCity: string | null = null;
  let location: string | null = null;
  let venueName: string | null = null;

  if (blob) {
    const rawTitle = blob.title;
    if (typeof rawTitle === "string" && rawTitle.trim()) {
      title = htmlUnescape(rawTitle.trim());
    }
    const rawCity = blob.venue_city;
    if (typeof rawCity === "string") explicitCity = rawCity;
    const rawLocation = blob.venue_address;
    if (typeof rawLocation === "string") location = rawLocation;
    const rawVenueName = blob.venue_name;
    if (typeof rawVenueName === "string" && rawVenueName) {
      venueName = rawVenueName.trim();
    }
  }

  return buildCanonicalEventPath({
    posterId: args.posterId,
    title,
    venueCity: explicitCity,
    venueAddress: location,
    venueName,
  });
}

export function toAbsoluteUrl(path: string, siteUrl: string): string {
  const base = siteUrl.replace(/\/+$/, "") + "/";
  const tail = path.replace(/^\/+/, "");
  return new URL(tail, base).toString();
}

/**
 * Absolute URL for an RFC 6570 URI template - preserves literal `{var}`
 * braces that `new URL(...)` would otherwise percent-encode to `%7B`/`%7D`
 * and break template substitution on the client.
 */
export function toAbsoluteTemplateUrl(
  pathTemplate: string,
  siteUrl: string,
): string {
  const base = siteUrl.replace(/\/+$/, "");
  return pathTemplate.startsWith("/")
    ? `${base}${pathTemplate}`
    : `${base}/${pathTemplate}`;
}
