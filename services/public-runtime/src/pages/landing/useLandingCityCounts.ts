/**
 * Fetch the authoritative per-city totals used by the header's city
 * selector chips. Falls back to a client-side aggregation over the
 * currently loaded events when the endpoint is unreachable, so an
 * outage shrinks the chip row instead of blanking it.
 */

import { createMemo, createResource } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { CityCount, EventSummary } from '@localpulse/api-contracts';
import { fetchCityCounts } from '@/lib/api';
import {
  collectCityContextOptions,
  type CityContextOption,
} from '@/utils/cityContext';

export interface UseLandingCityCountsArgs {
  isBrowser: boolean;
  fallbackEvents: Accessor<EventSummary[]>;
  limit: number;
}

export function useLandingCityCounts(args: UseLandingCityCountsArgs): {
  options: Accessor<CityContextOption[]>;
} {
  const [serverCities] = createResource<CityCount[] | null>(async () => {
    if (!args.isBrowser) return null;
    try {
      const response = await fetchCityCounts();
      return response.cities;
    } catch {
      return null;
    }
  });

  const options = createMemo<CityContextOption[]>(() => {
    const cities = serverCities();
    // An array — even empty — is an authoritative answer from the
    // backend; render it as-is. `null` (SSR / network failure) or
    // `undefined` (resource still loading) both fall back to the
    // client-side aggregation so the chip row is populated from
    // whatever the landing has on screen rather than blanking out.
    if (Array.isArray(cities)) {
      return cities
        .slice(0, args.limit)
        .map((c) => ({ city: c.city, slug: c.slug, count: c.count }));
    }
    return collectCityContextOptions(args.fallbackEvents(), args.limit);
  });

  return { options };
}
