import { z } from 'zod';

import { googlePlacesSearchText } from '../tools/google_places.js';

export const VenueDataSchema = z
  .object({
    name: z.string().optional(),
    address: z.string().optional(),
    place_id: z.string().optional(),
    google_maps_uri: z.string().url().optional(),
    provider: z.string().default('google_places')
  })
  .passthrough();

export async function resolveVenue(opts: {
  googlePlacesApiKey?: string;
  venueName?: string;
  city?: string;
}): Promise<z.infer<typeof VenueDataSchema> | null> {
  const venueName = opts.venueName?.trim();
  if (!venueName) return null;

  if (!opts.googlePlacesApiKey) {
    return {
      name: venueName,
      address: opts.city ?? null,
      provider: 'heuristic'
    } as any;
  }

  const q = `${venueName} ${opts.city ?? ''}`.trim();
  let places: any[] = [];
  try {
    places = await googlePlacesSearchText(opts.googlePlacesApiKey, q, {
      languageCode: 'en',
      regionCode: 'NL',
      pageSize: 5,
      timeoutMs: 12_000
    });
  } catch (e) {
    return {
      name: venueName,
      address: opts.city ?? null,
      provider: 'google_places_error'
    } as any;
  }

  if (places.length === 0) {
    return {
      name: venueName,
      address: opts.city ?? null,
      provider: 'google_places'
    } as any;
  }

  // Simple deterministic pick: first result.
  const p0 = places[0];
  return {
    name: p0.displayName ?? venueName,
    address: p0.formattedAddress ?? opts.city ?? null,
    place_id: p0.id,
    google_maps_uri: p0.googleMapsUri,
    provider: 'google_places'
  };
}
