import type { CatalogListEvent } from "@localpulse/api-contracts";
import { ApiError } from "./client";

export interface CatalogCity {
  city: string;
  slug: string;
  country: string;
  venue_count: number;
  today_count: number;
  tomorrow_count: number;
  next_week_count: number;
  upcoming_count: number;
  json_url: string;
  ics_url: string;
}

export interface CatalogResponse {
  total_events: number;
  total_cities: number;
  mcp_url: string;
  cities: CatalogCity[];
}

export interface CityCatalogResponse {
  city: string;
  slug: string;
  country: string;
  venue_count: number;
  total_upcoming: number;
  json_url: string;
  ics_url: string;
  events: CatalogListEvent[];
}

async function fetchRootJson<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new ApiError(
      `Catalog request failed: ${response.status} ${response.statusText}`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

export async function fetchCatalog(): Promise<CatalogResponse> {
  return fetchRootJson<CatalogResponse>("/catalog.json");
}

export async function fetchCityCatalog(
  citySlug: string,
): Promise<CityCatalogResponse> {
  const slug = encodeURIComponent(citySlug.trim());
  return fetchRootJson<CityCatalogResponse>(`/${slug}.json?view=list`);
}
