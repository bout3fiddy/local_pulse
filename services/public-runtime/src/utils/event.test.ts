import { describe, expect, it } from 'vitest';
import type { EventDetail, EventSummary } from '@/types/event';
import type { UserPoster } from '@/lib/api/events';
import {
  createSlug,
  createEventSlug,
  createEventSummaryFromDetail,
  createEventSummaryFromUserPoster,
  findEventBySlug,
  getEarliestEventDate,
  getEventLocationLine,
  getNextTodayTransitionMs,
  isEventPast,
  isEventToday,
  isEventUpcoming,
  isEventWeekend,
  pickRandomEvents,
  sortEventsByDate,
} from './event';

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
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

describe('getEventLocationLine', () => {
  it('prefers venue and city when available', () => {
    const result = getEventLocationLine({
      ...BASE_EVENT,
      venue_name: 'Venue Name',
      venue_city: 'Utrecht',
    });

    expect(result).toBe('Venue Name, Utrecht');
  });

  it('falls back to venue or city when only one is present', () => {
    expect(getEventLocationLine({ ...BASE_EVENT, venue_name: 'Venue' })).toBe('Venue');
    expect(getEventLocationLine({ ...BASE_EVENT, venue_city: 'City' })).toBe('City');
  });

  it('decodes HTML entities in location fields', () => {
    const result = getEventLocationLine({
      ...BASE_EVENT,
      venue_name: 'R&amp;B Hall',
      venue_city: 'St. Paul',
    });

    expect(result).toBe('R&B Hall, St. Paul');
  });
});

describe('createEventSummaryFromUserPoster', () => {
  it('preserves published flag from poster payload', () => {
    const poster: UserPoster = {
      poster_id: 'poster-9',
      poster_url: '/poster.jpg',
      title: 'Poster',
      venue_name: null,
      venue_city: null,
      event_date: null,
      status: 'compiled',
      created_at: '',
      published: false,
    };

    const summary = createEventSummaryFromUserPoster(poster);
    expect(summary.published).toBe(false);
  });
});

describe('createEventSummaryFromDetail', () => {
  it('accepts public event payloads without raw storage paths', () => {
    const detail: EventDetail = {
      poster: {
        poster_id: 'poster-9',
        status: 'compiled',
        poster_text: null,
        overall_theme: 'Neon',
        visual_style: null,
        atmosphere: 'Late-night',
        atmosphere_tags: null,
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
      event: {
        event_id: 'event-9',
        title: 'Poster',
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        location: null,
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
      },
      poster_url: '/poster.jpg',
      poster_media: [
        {
          id: 'media-1',
          poster_id: 'poster-9',
          media_type: 'image',
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/media.jpg',
          preview_url: '/preview.jpg',
        },
      ],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    };

    const summary = createEventSummaryFromDetail(detail);

    expect(summary.poster_id).toBe('poster-9');
    expect(summary.poster_media[0]?.media_url).toBe('/media.jpg');
  });

  it('derives event_type from type_tags', () => {
    const detail: EventDetail = {
      poster: {
        poster_id: 'poster-10',
        status: 'compiled',
        poster_text: null,
        overall_theme: null,
        visual_style: null,
        atmosphere: null,
        atmosphere_tags: null,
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
      event: {
        event_id: 'event-10',
        title: 'Concert',
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        location: null,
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
        type_tags: ['live_music'],
      },
      poster_url: '/poster.jpg',
      poster_media: [],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    };

    const summary = createEventSummaryFromDetail(detail);
    expect(summary.event_type).toBe('live_music');
  });

  it('returns null event_type when type_tags is empty', () => {
    const detail: EventDetail = {
      poster: {
        poster_id: 'poster-11',
        status: 'compiled',
        poster_text: null,
        overall_theme: null,
        visual_style: null,
        atmosphere: null,
        atmosphere_tags: null,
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
      event: {
        event_id: 'event-11',
        title: 'Unknown',
        description: null,
        schedule: null,
        event_datetime: null,
        event_datetimes: null,
        location: null,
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
        type_tags: [],
      },
      poster_url: '/poster.jpg',
      poster_media: [],
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
    };

    const summary = createEventSummaryFromDetail(detail);
    expect(summary.event_type).toBeNull();
  });
});

describe('isEventUpcoming', () => {
  const referenceDate = new Date('2026-01-01T00:00:00.000Z');

  it('returns true for events on or after today', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-01-01' };
    expect(isEventUpcoming(event, referenceDate)).toBe(true);
  });

  it('returns false for past events', () => {
    const event = { ...BASE_EVENT, event_datetime: '2025-12-31' };
    expect(isEventUpcoming(event, referenceDate)).toBe(false);
  });

  it('uses event_datetimes when event_datetime is missing', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2025-12-31', '2026-01-02'],
    };
    expect(isEventUpcoming(event, referenceDate)).toBe(true);
  });

  it('returns false when all event_datetimes are in the past', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2025-12-30', '2025-12-31'],
    };
    expect(isEventUpcoming(event, referenceDate)).toBe(false);
  });

  it('treats same-day timed events as upcoming through end of UTC day', () => {
    const elapsed = { ...BASE_EVENT, event_datetime: '2026-02-22T10:00:00.000Z' };

    // Still upcoming later the same UTC day
    expect(isEventUpcoming(elapsed, new Date('2026-02-22T12:00:00.000Z'))).toBe(true);
    expect(isEventUpcoming(elapsed, new Date('2026-02-22T23:59:59.999Z'))).toBe(true);
    // No longer upcoming after midnight
    expect(isEventUpcoming(elapsed, new Date('2026-02-23T00:00:00.000Z'))).toBe(false);
  });

  it('handles offset datetimes using UTC day of the resolved instant', () => {
    // 2026-02-22T00:30:00+14:00 resolves to 2026-02-21T10:30:00Z
    const event = { ...BASE_EVENT, event_datetime: '2026-02-22T00:30:00+14:00' };

    expect(isEventUpcoming(event, new Date('2026-02-21T09:00:00.000Z'))).toBe(true);
    // Still upcoming same UTC day (Feb 21)
    expect(isEventUpcoming(event, new Date('2026-02-21T12:00:00.000Z'))).toBe(true);
    // Past after midnight UTC Feb 22
    expect(isEventUpcoming(event, new Date('2026-02-22T00:00:00.000Z'))).toBe(false);
  });

  it('keeps date-only events upcoming through the end of their UTC day', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-02-22' };

    expect(isEventUpcoming(event, new Date('2026-02-22T23:59:59.999Z'))).toBe(true);
    expect(isEventUpcoming(event, new Date('2026-02-23T00:00:00.000Z'))).toBe(false);
  });
});

describe('isEventPast', () => {
  const referenceDate = new Date('2026-01-01T00:00:00.000Z');

  it('returns true when all event dates are before today', () => {
    const event = { ...BASE_EVENT, event_datetime: '2025-12-31' };
    expect(isEventPast(event, referenceDate)).toBe(true);
  });

  it('returns false for events on or after today', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-01-01' };
    expect(isEventPast(event, referenceDate)).toBe(false);
  });

  it('returns false when any event date is upcoming', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2025-12-31', '2026-01-02'],
    };
    expect(isEventPast(event, referenceDate)).toBe(false);
  });

  it('returns false when no dates are available', () => {
    expect(isEventPast(BASE_EVENT, referenceDate)).toBe(false);
  });

  it('treats same-day timed events as not past until end of UTC day', () => {
    const elapsed = { ...BASE_EVENT, event_datetime: '2026-02-22T10:00:00.000Z' };

    // Not past later the same UTC day
    expect(isEventPast(elapsed, new Date('2026-02-22T12:00:00.000Z'))).toBe(false);
    expect(isEventPast(elapsed, new Date('2026-02-22T23:59:59.999Z'))).toBe(false);
    // Past after midnight
    expect(isEventPast(elapsed, new Date('2026-02-23T00:00:00.000Z'))).toBe(true);
  });

  it('marks offset datetimes as past after their resolved UTC day ends', () => {
    // 2026-02-22T00:30:00+14:00 resolves to 2026-02-21T10:30:00Z (UTC day Feb 21)
    const event = { ...BASE_EVENT, event_datetime: '2026-02-22T00:30:00+14:00' };

    expect(isEventPast(event, new Date('2026-02-21T09:00:00.000Z'))).toBe(false);
    // Still not past same UTC day
    expect(isEventPast(event, new Date('2026-02-21T12:00:00.000Z'))).toBe(false);
    // Past after midnight UTC Feb 22
    expect(isEventPast(event, new Date('2026-02-22T00:00:00.000Z'))).toBe(true);
  });
});

describe('isEventToday', () => {
  it('returns false when no dates are available', () => {
    expect(isEventToday(BASE_EVENT, new Date('2026-03-15T12:00:00Z'))).toBe(false);
  });

  it('returns true for a date-only event during its UTC day', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15' };
    expect(isEventToday(event, new Date('2026-03-15T10:00:00Z'))).toBe(true);
  });

  it('returns false for a date-only event after its UTC day', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15' };
    expect(isEventToday(event, new Date('2026-03-16T00:00:00Z'))).toBe(false);
  });

  it('returns true for a timed event after start, same UTC day', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    expect(isEventToday(event, new Date('2026-03-15T18:00:00Z'))).toBe(true);
  });

  it('returns true for a timed event before its start but same UTC day', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    expect(isEventToday(event, new Date('2026-03-15T09:00:00Z'))).toBe(true);
  });

  it('returns false for a timed event after midnight UTC', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T22:00:00Z' };
    expect(isEventToday(event, new Date('2026-03-16T00:00:01Z'))).toBe(false);
  });

  it('returns true at exact start of UTC day (inclusive)', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    expect(isEventToday(event, new Date('2026-03-15T00:00:00Z'))).toBe(true);
  });

  it('returns false at exact midnight end (exclusive)', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    expect(isEventToday(event, new Date('2026-03-16T00:00:00Z'))).toBe(false);
  });

  it('returns true for multi-day events when any date is today', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-03-14', '2026-03-16'],
    };
    // Reference is on 2026-03-16 — second date is today
    expect(isEventToday(event, new Date('2026-03-16T12:00:00Z'))).toBe(true);
  });

  it('returns false for multi-day events when no date is today', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-03-14', '2026-03-16'],
    };
    // Reference is 2026-03-15 — between dates, neither matches
    expect(isEventToday(event, new Date('2026-03-15T12:00:00Z'))).toBe(false);
  });
});

describe('getNextTodayTransitionMs', () => {
  it('returns null for events without dates', () => {
    expect(getNextTodayTransitionMs(BASE_EVENT)).toBe(null);
  });

  it('returns the start time for a future event', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    const result = getNextTodayTransitionMs(event, new Date('2026-03-15T10:00:00Z'));
    expect(result).toBe(new Date('2026-03-15T14:00:00Z').getTime());
  });

  it('returns midnight for a currently-today timed event', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-15T14:00:00Z' };
    const result = getNextTodayTransitionMs(event, new Date('2026-03-15T18:00:00Z'));
    expect(result).toBe(Date.UTC(2026, 2, 16)); // midnight 2026-03-16
  });

  it('returns the nearest future transition for multi-date events', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-03-14', '2026-03-20'],
    };
    // During first date, next transition is end of first date (midnight 2026-03-15)
    const result = getNextTodayTransitionMs(event, new Date('2026-03-14T12:00:00Z'));
    expect(result).toBe(Date.UTC(2026, 2, 15));
  });

  it('returns null when all transitions are in the past', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-10' };
    expect(getNextTodayTransitionMs(event, new Date('2026-03-12T00:00:00Z'))).toBe(null);
  });
});

describe('isEventWeekend', () => {
  it('returns true for a Saturday date-only event', () => {
    // 2026-03-28 is a Saturday
    const event = { ...BASE_EVENT, event_datetime: '2026-03-28' };
    expect(isEventWeekend(event)).toBe(true);
  });

  it('returns true for a Sunday date-only event', () => {
    // 2026-03-29 is a Sunday
    const event = { ...BASE_EVENT, event_datetime: '2026-03-29' };
    expect(isEventWeekend(event)).toBe(true);
  });

  it('returns false for a weekday date-only event', () => {
    // 2026-03-30 is a Monday
    const event = { ...BASE_EVENT, event_datetime: '2026-03-30' };
    expect(isEventWeekend(event)).toBe(false);
  });

  it('returns true for a timed Saturday event', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-03-28T20:00:00Z' };
    expect(isEventWeekend(event)).toBe(true);
  });

  it('returns false for an undated event', () => {
    expect(isEventWeekend(BASE_EVENT)).toBe(false);
  });

  it('returns true if any date in event_datetimes is a weekend', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-03-27', '2026-03-28'], // Friday + Saturday
    };
    expect(isEventWeekend(event)).toBe(true);
  });

  it('returns false when all event_datetimes are weekdays', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-03-23', '2026-03-24'], // Monday + Tuesday
    };
    expect(isEventWeekend(event)).toBe(false);
  });
});

describe('pickRandomEvents', () => {
  it('returns a deterministic subset when random source is fixed', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'a' },
      { ...BASE_EVENT, poster_id: 'b' },
      { ...BASE_EVENT, poster_id: 'c' },
    ];
    const result = pickRandomEvents(events, 2, () => 0.999);
    expect(result.map((event) => event.poster_id)).toEqual(['a', 'b']);
  });
});

describe('createSlug', () => {
  it('transliterates accented characters when possible', () => {
    expect(createSlug('Beyoncé')).toBe('beyonce');
    expect(createSlug('São Paulo')).toBe('sao-paulo');
  });

  it('preserves non-latin characters when transliteration fails', () => {
    expect(createSlug('東京 ナイト')).toBe('東京-ナイト');
  });

  it('removes punctuation and collapses separators', () => {
    expect(createSlug('Hello, world!!!')).toBe('hello-world');
    expect(createSlug('Rock__and--Roll')).toBe('rock-and-roll');
  });

  it('trims trailing hyphens after truncation', () => {
    expect(createSlug('Hello world', 6)).toBe('hello');
  });
});

describe('getEarliestEventDate', () => {
  it('returns null for events with no dates', () => {
    expect(getEarliestEventDate(BASE_EVENT)).toBe(null);
  });

  it('returns the date when event_datetime is set', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-02-15' };
    const result = getEarliestEventDate(event);
    expect(result?.toISOString().slice(0, 10)).toBe('2026-02-15');
  });

  it('uses event_datetimes when event_datetime is missing', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2026-02-20', '2026-02-15', '2026-02-25'],
    };
    const result = getEarliestEventDate(event);
    expect(result?.toISOString().slice(0, 10)).toBe('2026-02-15');
  });
});

describe('sortEventsByDate', () => {
  it('sorts events by earliest date ascending', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'late', event_datetime: '2026-02-20' },
      { ...BASE_EVENT, poster_id: 'early', event_datetime: '2026-02-15' },
      { ...BASE_EVENT, poster_id: 'middle', event_datetime: '2026-02-17' },
    ];

    const sorted = sortEventsByDate(events);
    expect(sorted.map((e) => e.poster_id)).toEqual(['early', 'middle', 'late']);
  });

  it('places events without dates at the end', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'no-date' },
      { ...BASE_EVENT, poster_id: 'has-date', event_datetime: '2026-02-15' },
    ];

    const sorted = sortEventsByDate(events);
    expect(sorted.map((e) => e.poster_id)).toEqual(['has-date', 'no-date']);
  });

  it('preserves order for events without dates', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'no-date-1' },
      { ...BASE_EVENT, poster_id: 'no-date-2' },
    ];

    const sorted = sortEventsByDate(events);
    expect(sorted.map((e) => e.poster_id)).toEqual(['no-date-1', 'no-date-2']);
  });

  it('does not mutate the original array', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'b', event_datetime: '2026-02-20' },
      { ...BASE_EVENT, poster_id: 'a', event_datetime: '2026-02-15' },
    ];

    sortEventsByDate(events);
    expect(events[0].poster_id).toBe('b');
  });

  it('uses event_datetimes for sorting when event_datetime is missing', () => {
    const events = [
      {
        ...BASE_EVENT,
        poster_id: 'dated',
        event_datetime: '2026-02-20',
      },
      {
        ...BASE_EVENT,
        poster_id: 'undated',
        event_datetimes: ['2026-02-17', '2026-02-15'],
      },
    ];

    const sorted = sortEventsByDate(events);
    expect(sorted.map((e) => e.poster_id)).toEqual(['undated', 'dated']);
  });
});

describe('createEventSlug', () => {
  it('appends poster id to the slug', () => {
    const event = {
      ...BASE_EVENT,
      poster_id: 'poster-42',
      title: 'City Nights',
      venue_city: 'New York',
    };

    expect(createEventSlug(event)).toBe('city-nights--poster-42');
  });

  it('falls back to poster id when title has no slug', () => {
    const event = {
      ...BASE_EVENT,
      poster_id: 'poster-99',
      title: '',
    };

    expect(createEventSlug(event)).toBe('poster-99');
  });
});

describe('findEventBySlug', () => {
  it('matches by poster id suffix', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'poster-1', title: 'First' },
      { ...BASE_EVENT, poster_id: 'poster-2', title: 'Second' },
    ];

    const match = findEventBySlug(events, 'second--poster-2');
    expect(match?.poster_id).toBe('poster-2');
  });

  it('matches by raw poster id', () => {
    const events = [
      { ...BASE_EVENT, poster_id: 'poster-1', title: 'First' },
      { ...BASE_EVENT, poster_id: 'poster-2', title: 'Second' },
    ];

    const match = findEventBySlug(events, 'poster-1');
    expect(match?.poster_id).toBe('poster-1');
  });
});
