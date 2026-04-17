/**
 * Venue autocomplete service. Port of
 * `src/local_pulse/public_runtime/services/venue_autocomplete_service.py`.
 *
 * Calls the Google Places client, normalizes each prediction to the
 * `{ name, address, label, place_id, google_maps_uri, provider }` shape,
 * and de-duplicates by lowercase label.
 */

import type { VenueSuggestion } from "@localpulse/api-contracts";

import {
  fetchGooglePlacesAutocomplete,
  type AutocompletePlacePrediction,
  type AutocompleteStructuredFormat,
} from "../clients/google-places";
import { getSettings } from "../config/env";
import { buildGoogleMapsUrl } from "../shared/maps-url-builder";
import { VENUE_AUTOCOMPLETE_MAX_RESULTS } from "../shared/venue-constants";

const PROVIDER = "google_places";

function cleanText(value: string | null | undefined): string {
  if (typeof value !== "string") return "";
  const trimmed = value.trim();
  return trimmed;
}

function structuredText(
  field:
    | {
        readonly text?: string | null;
      }
    | null
    | undefined,
): string {
  if (!field) return "";
  return cleanText(field.text);
}

/**
 * Extract `{ name, address }` from a prediction's structured_format /
 * text, mirroring `_normalize_prediction` in Python.
 */
function normalizePrediction(prediction: AutocompletePlacePrediction): {
  readonly name: string;
  readonly address: string;
  readonly placeId: string | null;
} {
  const structured: AutocompleteStructuredFormat | null =
    prediction.structuredFormat ?? prediction.structured_format ?? null;

  let name = "";
  let address = "";
  if (structured) {
    const main = structured.mainText ?? structured.main_text;
    const secondary = structured.secondaryText ?? structured.secondary_text;
    name = structuredText(main ?? null);
    address = structuredText(secondary ?? null);
  }
  if (!name) {
    name = structuredText(prediction.text ?? null);
  }
  const placeId = cleanText(prediction.placeId ?? prediction.place_id) || null;
  return { name, address, placeId };
}

function buildLabel(name: string, address: string): string {
  if (name && address) return `${name} - ${address}`;
  return name || address;
}

/**
 * Build the Python-compatible suggestion list from Google Places predictions.
 */
export function buildVenueSuggestions(
  predictions: readonly AutocompletePlacePrediction[],
): VenueSuggestion[] {
  const results: VenueSuggestion[] = [];
  const seen = new Set<string>();
  for (const prediction of predictions) {
    const { name, address, placeId } = normalizePrediction(prediction);
    const label = buildLabel(name, address);
    if (!label) continue;
    const dedupe = label.toLowerCase();
    if (seen.has(dedupe)) continue;
    seen.add(dedupe);
    results.push({
      name: name || null,
      address,
      label,
      place_id: placeId,
      google_maps_uri: buildGoogleMapsUrl(name || null, address || null, placeId),
      provider: PROVIDER,
    });
  }
  return results;
}

export interface FetchVenueSuggestionsOptions {
  readonly query: string;
  readonly maxResults?: number;
}

/**
 * Fetch + normalize venue autocomplete suggestions. Returns an empty list
 * when no API key is configured OR the provider returns no usable
 * predictions. Throws on HTTP/schema failures so the route can surface 500.
 */
export async function fetchVenueSuggestions(
  options: FetchVenueSuggestionsOptions,
): Promise<VenueSuggestion[]> {
  const maxResults = options.maxResults ?? VENUE_AUTOCOMPLETE_MAX_RESULTS;
  const settings = getSettings();
  const apiKey = settings.google.placesApiKey;
  if (!apiKey) {
    throw new Error(
      "Venue autocomplete is unavailable: geocoding API key missing",
    );
  }

  const payload = await fetchGooglePlacesAutocomplete(
    { apiKey },
    { query: options.query },
  );

  const predictions: AutocompletePlacePrediction[] = [];
  for (const suggestion of payload.suggestions) {
    const prediction =
      suggestion.placePrediction ?? suggestion.place_prediction;
    if (prediction) predictions.push(prediction);
  }

  const suggestions = buildVenueSuggestions(predictions);
  return suggestions.slice(0, maxResults);
}
