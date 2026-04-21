/**
 * Canonical SEO URL construction.
 *
 * Two primary entry points:
 *   - `buildEventPathFromDetail(detail)`         — used by route handlers
 *     to canonicalize a resolved event's URL.
 *   - `buildEventPathFromSearchBlob({ poster_id, search_blob })` —
 *     used by the sitemap builder (which has only a raw search blob).
 */

import type { EventDetail } from "@localpulse/api-contracts";

import { createSlug } from "./slug";
import { htmlUnescape } from "../events/html-unescape";

const LOCATION_WITH_COUNTRY_PARTS = 3;
const LOCATION_TWO_PARTS = 2;
const POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH = 3;

function normalizeLocationCityCandidate(candidate: string): string {
  const trimmed = candidate.trim();
  if (!trimmed) return candidate;
  let tokens = trimmed.split(/\s+/).filter((t) => t.length > 0);

  while (tokens.length > 0 && /\d/.test(tokens[0]!)) {
    tokens = tokens.slice(1);
  }

  while (
    tokens.length > 1 &&
    /^[A-Za-z]+$/.test(tokens[0]!) &&
    tokens[0] === tokens[0]!.toUpperCase() &&
    tokens[0]!.length <= POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH
  ) {
    tokens = tokens.slice(1);
  }

  if (tokens.length === 0) return candidate;
  return tokens.join(" ");
}

function slugifyCityCandidate(candidate: string | null | undefined): string | null {
  if (!candidate) return null;
  const slug = createSlug(normalizeLocationCityCandidate(candidate));
  return slug || null;
}

export function normalizeCitySlugForLookup(
  citySlug: string | null | undefined,
): string | null {
  if (citySlug === null || citySlug === undefined) return null;
  const normalized = createSlug(citySlug);
  return normalized || null;
}

function isVenueLocationSegment(
  segment: string,
  venueName: string | null | undefined,
): boolean {
  if (!venueName) return false;
  const segmentSlug = createSlug(normalizeLocationCityCandidate(segment.trim()));
  const venueSlug = createSlug(venueName.trim());
  if (!segmentSlug || !venueSlug) return false;
  return segmentSlug === venueSlug;
}

function selectLocationCityCandidate(
  parts: string[],
  venueName: string | null | undefined,
): string {
  if (parts.length >= LOCATION_WITH_COUNTRY_PARTS) {
    return parts[parts.length - 2]!;
  }
  if (
    parts.length === LOCATION_TWO_PARTS &&
    isVenueLocationSegment(parts[0]!, venueName)
  ) {
    return parts[1]!;
  }
  return parts[0]!;
}

function citySlugFromLocation(
  location: string | null | undefined,
  venueName: string | null | undefined,
): string | null {
  if (typeof location !== "string" || !location.trim()) return null;
  const parts = location
    .split(",")
    .map((p) => p.trim())
    .filter((p) => p.length > 0);
  if (parts.length === 0) return null;
  const candidate = selectLocationCityCandidate(parts, venueName);
  return slugifyCityCandidate(candidate);
}

export function resolveCitySlug(options: {
  explicitCity?: string | null;
  location?: string | null;
  venueName?: string | null;
}): string | null {
  const { explicitCity, location, venueName } = options;
  if (typeof explicitCity === "string" && explicitCity.trim()) {
    const slug = slugifyCityCandidate(explicitCity.trim());
    if (slug) return slug;
  }
  return citySlugFromLocation(location, venueName);
}

export function buildEventSlug(title: string | null | undefined, posterId: string): string {
  const titleSlug = createSlug((title ?? "").trim());
  if (!titleSlug) return posterId;
  return `${titleSlug}--${posterId}`;
}

export function buildEventPath(args: {
  citySlug: string | null;
  eventSlug: string;
}): string {
  const { citySlug, eventSlug } = args;
  if (citySlug) return `/events/${citySlug}/e/${eventSlug}/`;
  return `/events/e/${eventSlug}/`;
}

function buildEventPathComponents(args: {
  title: string | null | undefined;
  posterId: string;
  explicitCity?: string | null;
  location?: string | null;
  venueName?: string | null;
}): { citySlug: string | null; eventSlug: string } {
  const citySlug = resolveCitySlug({
    explicitCity: args.explicitCity ?? null,
    location: args.location ?? null,
    venueName: args.venueName ?? null,
  });
  return {
    citySlug,
    eventSlug: buildEventSlug(args.title, args.posterId),
  };
}

export function buildEventPathFromDetail(detail: EventDetail): string {
  const { citySlug, eventSlug } = buildEventPathComponents({
    title: detail.event.title,
    posterId: detail.poster.poster_id,
    explicitCity: detail.venue_city,
    venueName: detail.venue_name,
  });
  return buildEventPath({ citySlug, eventSlug });
}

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

  const { citySlug, eventSlug } = buildEventPathComponents({
    title,
    posterId: args.posterId,
    explicitCity,
    location,
    venueName,
  });
  return buildEventPath({ citySlug, eventSlug });
}

export function toAbsoluteUrl(path: string, siteUrl: string): string {
  const base = siteUrl.replace(/\/+$/, "") + "/";
  const tail = path.replace(/^\/+/, "");
  return new URL(tail, base).toString();
}

/**
 * Absolute URL for an RFC 6570 URI template — preserves literal `{var}`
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
