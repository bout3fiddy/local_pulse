import { describe, expect, it } from 'vitest';
import type { EventSummary } from '@/types/event';
import {
  createSlug,
  getEventLocationLine,
  isEventUpcoming,
  pickRandomEvents,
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
  performers: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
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

describe('isEventUpcoming', () => {
  const referenceDate = new Date(2026, 0, 1);

  it('returns true for events on or after today', () => {
    const event = { ...BASE_EVENT, event_datetime: '2026-01-01' };
    expect(isEventUpcoming(event, referenceDate)).toBe(true);
  });

  it('returns false for past events', () => {
    const event = { ...BASE_EVENT, event_datetime: '2025-12-31' };
    expect(isEventUpcoming(event, referenceDate)).toBe(false);
  });

  it('uses event_datetimes when provided', () => {
    const event = {
      ...BASE_EVENT,
      event_datetimes: ['2025-12-31', '2026-01-02'],
    };
    expect(isEventUpcoming(event, referenceDate)).toBe(true);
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
