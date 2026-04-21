/**
 * Google Places Autocomplete (New) client.
 *
 * - Uses `safeFetch` for SSRF protection.
 * - Sends `X-Goog-Api-Key` + `X-Goog-FieldMask` headers.
 * - Returns validated `AutocompleteResponsePayload`; callers normalize into
 *   suggestion records.
 */

import { z } from "zod";

import { getSettings } from "../config/env";
import { safeFetch } from "../shared/fetch";
import { GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS } from "../shared/venue-constants";

export const DEFAULT_FIELD_MASK =
  "suggestions.placePrediction.placeId," +
  "suggestions.placePrediction.structuredFormat," +
  "suggestions.placePrediction.text";

/** Fields requested from the Places Details endpoint for venue-city resolution
 * (Fix 7). We only need the address components; the full body includes
 * photos, opening hours, etc. that we pay for but don't use. */
export const DEFAULT_DETAILS_FIELD_MASK =
  "id,displayName,addressComponents,formattedAddress,location";

const TextSchema = z
  .object({ text: z.string().nullish() })
  .passthrough()
  .nullish();

const StructuredFormatSchema = z
  .object({
    mainText: TextSchema.optional(),
    main_text: TextSchema.optional(),
    secondaryText: TextSchema.optional(),
    secondary_text: TextSchema.optional(),
  })
  .passthrough()
  .nullish();

const PlacePredictionSchema = z
  .object({
    placeId: z.string().nullish(),
    place_id: z.string().nullish(),
    structuredFormat: StructuredFormatSchema.optional(),
    structured_format: StructuredFormatSchema.optional(),
    text: TextSchema.optional(),
  })
  .passthrough();

const SuggestionSchema = z
  .object({
    placePrediction: PlacePredictionSchema.optional(),
    place_prediction: PlacePredictionSchema.optional(),
  })
  .passthrough();

export const AutocompleteResponsePayloadSchema = z
  .object({
    suggestions: z.array(SuggestionSchema).default([]),
  })
  .passthrough();

export type AutocompleteResponsePayload = z.infer<
  typeof AutocompleteResponsePayloadSchema
>;

export type AutocompletePlacePrediction = z.infer<typeof PlacePredictionSchema>;
export type AutocompleteStructuredFormat = z.infer<
  typeof StructuredFormatSchema
>;

// --- Place Details schema --------------------------------------------------
//
// The Places Details (New) endpoint returns address components with both
// `types` and `longText` / `shortText`. We only read `types` + one of the
// text fields; everything else is tolerated via `.passthrough()`.
const AddressComponentSchema = z
  .object({
    types: z.array(z.string()).default([]),
    longText: z.string().nullish(),
    shortText: z.string().nullish(),
  })
  .passthrough();

export const PlaceDetailsResponseSchema = z
  .object({
    id: z.string().nullish(),
    displayName: z
      .object({ text: z.string().nullish() })
      .passthrough()
      .nullish(),
    addressComponents: z.array(AddressComponentSchema).default([]),
    formattedAddress: z.string().nullish(),
  })
  .passthrough();

export type PlaceDetailsResponse = z.infer<typeof PlaceDetailsResponseSchema>;
export type PlaceAddressComponent = z.infer<typeof AddressComponentSchema>;

export class GooglePlacesAPIError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GooglePlacesAPIError";
  }
}

export interface GooglePlacesClientOptions {
  readonly apiKey: string;
  readonly apiUrl?: string;
  readonly timeoutMs?: number;
}

export interface AutocompleteOptions {
  readonly query: string;
  readonly fieldMask?: string;
}

/**
 * Call the Google Places autocomplete endpoint and return the parsed
 * payload. Throws `GooglePlacesAPIError` on non-2xx status or schema
 * mismatch. The caller maps suggestions into the frontend shape.
 */
export async function fetchGooglePlacesAutocomplete(
  options: GooglePlacesClientOptions,
  request: AutocompleteOptions,
): Promise<AutocompleteResponsePayload> {
  const settings = getSettings();
  const apiKey = options.apiKey;
  const apiUrl = options.apiUrl ?? settings.google.placesAutocompleteApiUrl;
  const fieldMask = request.fieldMask ?? DEFAULT_FIELD_MASK;
  const timeoutMs =
    options.timeoutMs ?? GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS * 1000;

  if (!apiKey) {
    throw new GooglePlacesAPIError(
      "Google Places API key required for autocomplete",
    );
  }
  if (!apiUrl) {
    throw new GooglePlacesAPIError(
      "Google Places autocomplete API URL is not configured",
    );
  }

  const response = await safeFetch(apiUrl, {
    method: "POST",
    timeoutMs,
    headers: {
      "Content-Type": "application/json",
      "X-Goog-Api-Key": apiKey,
      "X-Goog-FieldMask": fieldMask,
    },
    body: JSON.stringify({ input: request.query }),
  });

  if (!response.ok) {
    throw new GooglePlacesAPIError(
      `Google Places autocomplete failed: HTTP ${response.status}`,
    );
  }

  const raw: unknown = await response.json();
  const parsed = AutocompleteResponsePayloadSchema.safeParse(raw);
  if (!parsed.success) {
    throw new GooglePlacesAPIError(
      "Google Places autocomplete response schema is invalid",
    );
  }
  return parsed.data;
}

/**
 * GET `{placesDetailsApiUrlBase}/{placeId}` — fetch address components +
 * display name for a resolved place. Used by the venue-city resolver
 * (Fix 7) to read the canonical `locality` after an autocomplete pick.
 *
 * Throws `GooglePlacesAPIError` on non-2xx or schema mismatch. Callers
 * in the publish hot-path catch and downgrade to "unverified" so the
 * publish doesn't wedge on a Google outage.
 */
export async function fetchGooglePlaceDetails(
  options: GooglePlacesClientOptions,
  placeId: string,
  overrides: { apiUrlBase?: string; fieldMask?: string } = {},
): Promise<PlaceDetailsResponse> {
  const settings = getSettings();
  const apiKey = options.apiKey;
  const base = overrides.apiUrlBase ?? settings.google.placesDetailsApiUrlBase;
  const fieldMask = overrides.fieldMask ?? DEFAULT_DETAILS_FIELD_MASK;
  const timeoutMs =
    options.timeoutMs ?? GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS * 1000;

  if (!apiKey) {
    throw new GooglePlacesAPIError("Google Places API key required for details");
  }
  if (!base) {
    throw new GooglePlacesAPIError(
      "Google Places details API URL base is not configured",
    );
  }
  if (!placeId) {
    throw new GooglePlacesAPIError("placeId required for details lookup");
  }

  const url = `${base.replace(/\/+$/, "")}/${encodeURIComponent(placeId)}`;
  const response = await safeFetch(url, {
    method: "GET",
    timeoutMs,
    headers: {
      "X-Goog-Api-Key": apiKey,
      "X-Goog-FieldMask": fieldMask,
    },
  });

  if (!response.ok) {
    throw new GooglePlacesAPIError(
      `Google Places details failed: HTTP ${response.status}`,
    );
  }

  const raw: unknown = await response.json();
  const parsed = PlaceDetailsResponseSchema.safeParse(raw);
  if (!parsed.success) {
    throw new GooglePlacesAPIError(
      "Google Places details response schema is invalid",
    );
  }
  return parsed.data;
}
