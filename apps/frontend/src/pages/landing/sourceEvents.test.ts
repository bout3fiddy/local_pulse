import { describe, expect, it } from 'vitest';
import type { EventSummary } from '@/types/event';
import { resolveSourceEvents } from './sourceEvents';

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Event',
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

function buildEvent(posterId: string, city: string): EventSummary {
  return {
    ...BASE_EVENT,
    poster_id: posterId,
    title: `Event ${posterId}`,
    venue_city: city,
  };
}

describe('resolveSourceEvents', () => {
  it('applies city context while browsing baseline events', () => {
    const baselineEvents = [buildEvent('1', 'Amsterdam'), buildEvent('2', 'Berlin')];

    const result = resolveSourceEvents({
      baselineEvents,
      searchActive: false,
      searchResults: [],
      cityContextSlug: 'amsterdam',
      searchCity: null,
    });

    expect(result.map((event) => event.poster_id)).toEqual(['1']);
  });

  it('does not re-filter search results by browse city context while search is active', () => {
    const searchResults = [buildEvent('1', 'Amsterdam-Noord'), buildEvent('2', 'Berlin')];

    const result = resolveSourceEvents({
      baselineEvents: [],
      searchActive: true,
      searchResults,
      cityContextSlug: 'amsterdam',
      searchCity: null,
    });

    expect(result.map((event) => event.poster_id)).toEqual(['1', '2']);
  });

  it('does not double-filter search results when explicit search city is set', () => {
    const searchResults = [buildEvent('2', 'Berlin')];

    const result = resolveSourceEvents({
      baselineEvents: [],
      searchActive: true,
      searchResults,
      cityContextSlug: 'amsterdam',
      searchCity: 'Berlin',
    });

    expect(result.map((event) => event.poster_id)).toEqual(['2']);
  });
});
