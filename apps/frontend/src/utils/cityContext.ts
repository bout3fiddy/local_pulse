import type { EventSummary } from '@/types/event';
import { createSlug } from '@/utils/eventSlug';
import { isEventPast } from '@/utils/event';

const CITY_PATH_REGEX = /^\/cities\/([^/]+)\/?$/;
const EVENT_PATH_WITH_CITY_REGEX = /^\/events\/([^/]+)\/e\/[^/]+\/?$/;

export interface CityContextOption {
  city: string;
  slug: string;
  count: number;
}

function safeDecodeURIComponent(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return '';
  }
}

export function getCitySlugFromPath(pathname: string): string | null {
  const match = CITY_PATH_REGEX.exec(pathname) ?? EVENT_PATH_WITH_CITY_REGEX.exec(pathname);
  if (!match?.[1]) return null;
  const decoded = safeDecodeURIComponent(match[1]);
  const slug = createSlug(decoded);
  return slug || null;
}

export function buildCityPath(citySlug: string | null): string {
  if (!citySlug) return '/';
  return `/cities/${encodeURIComponent(citySlug)}/`;
}

export function collectCityContextOptions(
  events: EventSummary[],
  limit: number
): CityContextOption[] {
  if (limit <= 0) return [];

  const bySlug = new Map<string, CityContextOption>();
  for (const event of events) {
    if (isEventPast(event)) continue;

    const city = event.venue_city?.trim();
    if (!city) continue;
    const slug = createSlug(city);
    if (!slug) continue;

    const existing = bySlug.get(slug);
    if (existing) {
      existing.count += 1;
      continue;
    }

    bySlug.set(slug, { city, slug, count: 1 });
  }

  return [...bySlug.values()]
    .sort((a, b) => b.count - a.count || a.city.localeCompare(b.city))
    .slice(0, limit);
}

export function filterEventsByCitySlug(
  events: EventSummary[],
  citySlug: string | null
): EventSummary[] {
  if (!citySlug) return events;

  return events.filter((event) => {
    const city = event.venue_city?.trim();
    if (!city) return false;
    return createSlug(city) === citySlug;
  });
}

export function getCityLabel(
  citySlug: string | null,
  cityOptions: CityContextOption[]
): string | null {
  if (!citySlug) return null;
  const option = cityOptions.find((entry) => entry.slug === citySlug);
  if (option) return option.city;

  return citySlug
    .split('-')
    .map((segment) => {
      if (!segment) return segment;
      return `${segment.charAt(0).toUpperCase()}${segment.slice(1)}`;
    })
    .join(' ');
}
