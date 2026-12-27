import { describe, it, expect } from 'vitest';
import type { EventDetail } from '@localpulse/api-contracts';
import {
  collectEventTags,
  extractHostname,
  splitVenueDisplay,
} from './eventPageUtils';

function makeDetail(
  overrides: {
    tags?: string[] | null;
    event_type?: string | null;
  } = {},
): EventDetail {
  return {
    event: {
      event_id: '1',
      title: 'Test',
      description: null,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      start_time_unknown: false,
      performers: null,
      pricing: null,
      event_page_url: null,
      event_type: overrides.event_type ?? null,
      is_recurring: false,
      recurrence_pattern: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      tags: overrides.tags ?? null,
    },
    poster: {
      poster_id: 'p1',
      status: 'ready',
      poster_text: null,
      visual_style: null,
      atmosphere: null,
      tags: null,
      target_audience: null,
      audience_tags: null,
      website_url: null,
      website_source: null,
      user_provided_urls: null,
      ticketing_url: null,
      vision_status: null,
      vision_completed_at: null,
      enriched_at: null,
    },
    poster_url: '',
    poster_media: [],
    entities: [],
    venue_name: null,
    venue_city: null,
    venue_maps_url: null,
  };
}

describe('collectEventTags', () => {
  it('returns tags from event and deduplicates against event_type case-insensitively', () => {
    const detail = makeDetail({
      event_type: 'live_music',
      tags: ['Live Music', 'live_music', 'warm', 'WARM', 'cultural'],
    });
    expect(collectEventTags(detail)).toEqual(['warm', 'cultural']);
  });

  it('returns empty when no tags exist', () => {
    expect(collectEventTags(makeDetail())).toEqual([]);
  });

  it('limits total tags to 6 and filters empty values', () => {
    const detail = makeDetail({
      tags: ['a', '', 'b', 'c', 'd', 'e', 'f', 'g', 'h'],
    });
    expect(collectEventTags(detail)).toEqual(['a', 'b', 'c', 'd', 'e', 'f']);
  });
});

describe('splitVenueDisplay', () => {
  it('joins venue and city with no stray space before comma', () => {
    expect(splitVenueDisplay('Paradiso', 'Amsterdam')).toEqual({
      linkText: 'Paradiso',
      suffix: ', Amsterdam',
    });
  });

  it('avoids duplicating city when venue name already ends with it', () => {
    expect(splitVenueDisplay('Comedy Café Amsterdam', 'Amsterdam')).toEqual({
      linkText: 'Comedy Café Amsterdam',
      suffix: '',
    });
  });

  it('handles city-only and missing venue cleanly', () => {
    expect(splitVenueDisplay(null, 'Utrecht')).toEqual({
      linkText: null,
      suffix: 'Utrecht',
    });
    expect(splitVenueDisplay(null, null)).toEqual({
      linkText: null,
      suffix: '',
    });
  });
});

describe('extractHostname', () => {
  it('strips www. and handles invalid URLs safely', () => {
    expect(extractHostname('https://www.paradiso.nl/en/tickets/123')).toBe('paradiso.nl');
    expect(extractHostname('https://ra.co/events/12345')).toBe('ra.co');
    expect(extractHostname('not a url')).toBeNull();
    expect(extractHostname(null)).toBeNull();
  });
});
