/**
 * Helpers for building Google Maps URLs. Port of `shared/maps_url_builder.py`.
 */

import { getSettings } from "../config/env";

export function buildGoogleMapsUrl(
  placeName: string | null | undefined,
  address: string | null | undefined,
  placeId: string | null | undefined,
): string | null {
  const parts = [placeName, address]
    .map((s) => (s ?? "").trim())
    .filter((s) => s.length > 0);
  let queryValue = parts.join(", ");
  if (!queryValue && placeId) {
    queryValue = placeId;
  }
  if (!queryValue) {
    return null;
  }

  const base = getSettings().google.mapsSearchBaseUrl.replace(/\/+$/, "");
  const queryEncoded = encodeURIComponent(queryValue);
  let url = `${base}/?api=1&query=${queryEncoded}`;
  if (placeId) {
    url = `${url}&query_place_id=${encodeURIComponent(placeId)}`;
  }
  return url;
}
