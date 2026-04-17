/**
 * Google Places Autocomplete (New) client. Port of
 * `src/local_pulse/integrations/google_places/autocomplete.py`.
 *
 * - Uses `safeFetch` for SSRF protection.
 * - Sends `X-Goog-Api-Key` + `X-Goog-FieldMask` headers, matching the
 *   DEFAULT_FIELD_MASK from the Python extractor.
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
