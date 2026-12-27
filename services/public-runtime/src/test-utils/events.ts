import type { EventSummary } from '@localpulse/api-contracts';

const BASE_EVENT_SUMMARY: EventSummary = {
  poster_id: 'test-123',
  title: 'Test Event',
  schedule: null,
  event_datetime: '2026-01-15T20:00:00Z',
  event_datetimes: null,
  runs: null,
  start_time_unknown: false,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  tags: null,
  event_type: null,
  poster_url: 'https://example.com/poster.jpg',
  poster_media: [],
  embed_urls: [],
  ticketing_url: null,
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

export function buildEventSummary(overrides: Partial<EventSummary> = {}): EventSummary {
  return { ...BASE_EVENT_SUMMARY, ...overrides };
}
