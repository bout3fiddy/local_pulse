import { describe, it, expect } from 'vitest';
import { collectEventTags } from './eventPageUtils';
import type { EventDetail } from '@localpulse/api-contracts';

function makeDetail(
  overrides: {
    tags?: string[] | null;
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
      performers: null,
      pricing: null,
      event_page_url: null,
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
  it('returns tags from event', () => {
    const detail = makeDetail({
      tags: ['warm', 'vibrant', 'cultural'],
    });
    expect(collectEventTags(detail)).toEqual(['warm', 'vibrant', 'cultural']);
  });

  it('returns empty when no tags exist', () => {
    expect(collectEventTags(makeDetail())).toEqual([]);
  });

  it('limits total tags to 6', () => {
    const detail = makeDetail({
      tags: ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'],
    });
    expect(collectEventTags(detail)).toEqual(['a', 'b', 'c', 'd', 'e', 'f']);
  });

  it('filters out falsy tag values', () => {
    const detail = makeDetail({
      tags: ['jazz', '', 'warm'],
    });
    expect(collectEventTags(detail)).toEqual(['jazz', 'warm']);
  });
});
