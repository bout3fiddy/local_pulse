import { describe, expect, it } from 'vitest';
import type { EventSummary } from '@localpulse/api-contracts';
import {
  buildCityPath,
  collectCityContextOptions,
  filterEventsByCitySlug,
  getCityLabel,
  getCitySlugFromPath,
} from './cityContext';

function buildEvent(
  posterId: string,
  venueCity: string | null,
  eventDatetime: string | null = null
): EventSummary {
  return {
    poster_id: posterId,
    title: `Event ${posterId}`,
    schedule: null,
    event_datetime: eventDatetime,
    event_datetimes: null,
    runs: null,
    start_time_unknown: false,
    venue_name: null,
    venue_city: venueCity,
    venue_maps_url: null,
    performers: null,
    pricing: null,
    tags: null,
    event_type: null,
    poster_url: `/api/posters/${posterId}.jpg`,
    poster_media: [],
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,    embed_urls: [],
    ticketing_url: null,

    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  };
}

describe('cityContext', () => {
  it('extracts a city slug from city routes only', () => {
    expect(getCitySlugFromPath('/cities/amsterdam/')).toBe('amsterdam');
    expect(getCitySlugFromPath('/cities/berlin')).toBe('berlin');
    expect(getCitySlugFromPath('/cities/%E0%A4%A/')).toBeNull();
    expect(getCitySlugFromPath('/')).toBeNull();
  });

  it('does not extract city from event paths (prevents back-navigation bug)', () => {
    expect(getCitySlugFromPath('/events/utrecht/e/night-market--poster-1/')).toBeNull();
    expect(getCitySlugFromPath('/events/amsterdam/e/cool-event--abc123/')).toBeNull();
  });

  it('builds city paths', () => {
    expect(buildCityPath('amsterdam')).toBe('/cities/amsterdam/');
    expect(buildCityPath(null)).toBe('/');
  });

  it('collects and sorts city options by count', () => {
    const events = [
      buildEvent('1', 'Amsterdam'),
      buildEvent('2', 'Berlin'),
      buildEvent('3', 'Amsterdam'),
      buildEvent('4', 'Lisbon'),
      buildEvent('5', null),
    ];

    expect(collectCityContextOptions(events, 3)).toEqual([
      { city: 'Amsterdam', slug: 'amsterdam', count: 2 },
      { city: 'Berlin', slug: 'berlin', count: 1 },
      { city: 'Lisbon', slug: 'lisbon', count: 1 },
    ]);
  });

  it('excludes past events from city option counts', () => {
    const events = [
      buildEvent('1', 'Amsterdam', '2020-01-01'),
      buildEvent('2', 'Amsterdam', '2099-01-01'),
      buildEvent('3', 'Amsterdam', '2020-01-02'),
      buildEvent('4', 'Berlin', '2099-01-03'),
    ];

    expect(collectCityContextOptions(events, 2)).toEqual([
      { city: 'Amsterdam', slug: 'amsterdam', count: 1 },
      { city: 'Berlin', slug: 'berlin', count: 1 },
    ]);
  });

  it('filters events by city slug', () => {
    const events = [
      buildEvent('1', 'Amsterdam'),
      buildEvent('2', 'Berlin'),
      buildEvent('3', 'Amsterdam'),
    ];

    expect(filterEventsByCitySlug(events, 'amsterdam').map((event) => event.poster_id)).toEqual([
      '1',
      '3',
    ]);
    expect(filterEventsByCitySlug(events, null).map((event) => event.poster_id)).toEqual([
      '1',
      '2',
      '3',
    ]);
  });

  it('resolves city labels from options and slug fallback', () => {
    const options = [{ city: 'Amsterdam', slug: 'amsterdam', count: 2 }];
    expect(getCityLabel('amsterdam', options)).toBe('Amsterdam');
    expect(getCityLabel('porto-alegre', options)).toBe('Porto Alegre');
    expect(getCityLabel(null, options)).toBeNull();
  });
});
