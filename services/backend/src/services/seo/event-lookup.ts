/**
 * Thin wrapper around `getEventBySlug` that applies the SEO route's
 * city-slug normalization before hitting the read-service.
 *
 * Applies the SEO route's city-slug normalization before hitting the read-service.
 */

import type { EventDetail } from "@localpulse/api-contracts";
import type { Sql } from "postgres";

import { getEventBySlug } from "../events/read-service";
import { normalizeCitySlugForLookup } from "./url";

export async function loadEventDetailBySlug(args: {
  sql: Sql;
  citySlug: string | null;
  eventSlug: string;
}): Promise<EventDetail | null> {
  const normalizedCity = normalizeCitySlugForLookup(args.citySlug);
  return getEventBySlug({
    sql: args.sql,
    city_slug: normalizedCity,
    event_slug: args.eventSlug,
    owner_email: null,
  });
}
