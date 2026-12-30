/**
 * `localpulse.cities.list` handler — returns cities in the catalog with
 * upcoming event counts, venue counts, and direct JSON/ICS feed URLs.
 */
import type {
  CitiesListArgs,
  CitiesListResult,
} from "@localpulse/api-contracts";

import { getSettings } from "../../../config/env";
import { getPool } from "../../../db/pool";
import { getCatalog } from "../../events/read-service";

export type CitiesListInput = CitiesListArgs;
export type { CitiesListResult };

export async function handleCitiesList(
  _input: CitiesListInput,
): Promise<CitiesListResult> {
  const catalog = await getCatalog({
    sql: getPool(),
    siteUrl: getSettings().services.siteUrl,
  });
  return {
    cities: catalog.cities.map((c) => ({
      city: c.city,
      slug: c.slug,
      country: c.country,
      venue_count: c.venue_count,
      upcoming_count: c.upcoming_count,
      json_url: c.json_url,
      ics_url: c.ics_url,
    })),
    total_events: catalog.total_events,
  };
}

export function toolText(result: CitiesListResult): string {
  const count = result.cities.length;
  return `${count} cit${count === 1 ? "y" : "ies"} (${result.total_events} upcoming events)\n${JSON.stringify(result)}`;
}
