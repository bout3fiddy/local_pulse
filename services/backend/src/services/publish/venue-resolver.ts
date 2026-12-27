/**
 * Resolve a venue's canonical city by asking Google Places (Fix 7).
 *
 * Why: ingest agents type `venue_city` free-form. Two Utrecht events
 * arrived labelled "Amsterdam" because the agent pattern-matched body
 * copy instead of looking up the venue. We can't hardcode
 * venue → city mappings (AGENTS.md: free-form entity vocabulary), but
 * Google Places already knows the canonical locality for a venue name.
 *
 * Flow:
 *   1. `fetchGooglePlacesAutocomplete` with a biased query
 *      "`<venue_name> <city_hint> <country, if given>`" → top prediction.
 *   2. `fetchGooglePlaceDetails(placeId)` → address components.
 *   3. Pull the component whose `types` contains `locality` (or
 *      `postal_town` as fallback) → that's the city; `country` gives
 *      the country.
 *
 * Failure modes:
 *   - no API key (dev env): returns `{ confidence: "none" }`; caller
 *     keeps the agent-submitted city.
 *   - Google rate-limit / network error: same. Never throws into the
 *     publish hot-path.
 *
 * Caching is intra-request (not across requests) — the resolver is
 * called once per publish before dedupe.
 */

import { countryNameFromCode, getCountryCode } from "@localpulse/api-contracts";

import {
  fetchGooglePlaceDetails as defaultFetchDetails,
  fetchGooglePlacesAutocomplete as defaultFetchAutocomplete,
  GooglePlacesAPIError,
  type AutocompleteResponsePayload,
  type PlaceAddressComponent,
  type PlaceDetailsResponse,
} from "../../clients/google-places";
import { getSettings } from "../../config/env";

export interface VenueCityResolution {
  readonly resolvedCity: string | null;
  readonly resolvedCountry: string | null;
  readonly placeId: string | null;
  readonly confidence: "high" | "low" | "none";
}

export interface ResolveVenueCityArgs {
  readonly venueName: string;
  readonly cityHint?: string | null;
  /** ISO code the draft gives. A match in another country is ignored. */
  readonly countryCode?: string | null;
}

/** Dependency-inject the Google Places calls so tests can stub them
 * without installing a global fetch — the production `safeFetch` uses
 * `undici.fetch` directly and is not stubbable via `globalThis.fetch`.
 */
export interface VenueResolverDeps {
  readonly fetchAutocomplete?: typeof defaultFetchAutocomplete;
  readonly fetchDetails?: typeof defaultFetchDetails;
}

export async function resolveVenueCity(
  args: ResolveVenueCityArgs,
  deps: VenueResolverDeps = {},
): Promise<VenueCityResolution> {
  const venueName = args.venueName?.trim();
  if (!venueName) {
    return { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" };
  }

  const settings = getSettings();
  const apiKey = settings.google.placesApiKey;
  if (!apiKey) {
    // Dev env or deliberate disablement — no venue resolution, keep the
    // agent-submitted city verbatim.
    return { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" };
  }

  const country = args.countryCode ? countryNameFromCode(args.countryCode) : null;
  const query = [venueName, args.cityHint?.trim() ?? "", country]
    .filter(Boolean)
    .join(" ");

  const fetchAutocomplete = deps.fetchAutocomplete ?? defaultFetchAutocomplete;
  const fetchDetails = deps.fetchDetails ?? defaultFetchDetails;

  try {
    const autocomplete: AutocompleteResponsePayload = await fetchAutocomplete(
      { apiKey },
      { query },
    );
    const prediction = autocomplete.suggestions?.[0]?.placePrediction
      ?? autocomplete.suggestions?.[0]?.place_prediction;
    const placeId = prediction?.placeId ?? prediction?.place_id;
    if (!placeId) {
      return { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" };
    }

    const details: PlaceDetailsResponse = await fetchDetails({ apiKey }, placeId);
    const resolvedCountry = extractCountryCode(details.addressComponents);
    if (args.countryCode && resolvedCountry && resolvedCountry !== args.countryCode) {
      return { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" };
    }
    const city = extractLocality(details.addressComponents);
    if (!city) {
      return { resolvedCity: null, resolvedCountry, placeId, confidence: "low" };
    }
    return { resolvedCity: city, resolvedCountry, placeId, confidence: "high" };
  } catch (err) {
    // Swallow errors — better to publish with the agent's city than to
    // wedge on a transient Google outage or upstream network failure.
    // `safeFetch` can throw timeout/abort/URL-validation errors in
    // addition to `GooglePlacesAPIError`; all of them are transient
    // from the venue resolver's perspective.
    if (
      err instanceof GooglePlacesAPIError
      || isTransientFetchError(err)
    ) {
      return { resolvedCity: null, resolvedCountry: null, placeId: null, confidence: "none" };
    }
    throw err;
  }
}

/** Network, timeout, abort, or URL-safety failure from `safeFetch`. The
 * Google Places clients do not wrap these, so the resolver has to match
 * them by duck-typing: AbortError on timeout, TypeError / generic Error
 * with `ECONN*` / `ENOTFOUND` / `UND_ERR_*` on connectivity, and any
 * Error whose message mentions the URL-validation guard. */
function isTransientFetchError(err: unknown): boolean {
  if (!(err instanceof Error)) return false;
  if (err.name === "AbortError") return true;
  const message = err.message;
  if (/ECONN|ENOTFOUND|EAI_AGAIN|ETIMEDOUT|UND_ERR_|fetch failed/i.test(message)) return true;
  if (/URL (is not allowed|validation|safety)/i.test(message)) return true;
  return false;
}

/**
 * Walk the Google address components and return the first component
 * whose `types` indicates a city-scope locality. Prefers `locality`
 * (municipality); falls back to `postal_town` (used in some EU
 * jurisdictions) and finally `administrative_area_level_2` as a
 * last resort.
 */
function extractLocality(
  components: readonly PlaceAddressComponent[],
): string | null {
  const preferences: readonly string[] = [
    "locality",
    "postal_town",
    "administrative_area_level_2",
  ];
  for (const pref of preferences) {
    for (const component of components) {
      if (!component.types?.includes(pref)) continue;
      const text = component.longText ?? component.shortText;
      if (text && text.trim().length > 0) return text.trim();
    }
  }
  return null;
}

function extractCountryCode(components: readonly PlaceAddressComponent[]): string | null {
  const country = components.find((component) => component.types?.includes("country"));
  if (!country) return null;
  const code = (country.shortText ?? "").toUpperCase();
  return countryNameFromCode(code) ? code : getCountryCode(country.longText ?? "");
}
