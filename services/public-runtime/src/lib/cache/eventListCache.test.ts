import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import type { EventsResponse } from '@localpulse/api-contracts';
import {
  clearEventListCache,
  readEventListCache,
  writeEventListCache,
  EVENT_LIST_CACHE_TTL_MS,
} from './eventListCache';

const EVENT_RESPONSE: EventsResponse = {
  events: [
    {
      poster_id: 'poster-1',
      title: 'Sample Event',
      schedule: null,
      event_datetime: null,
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
      is_recurring: false,
      recurrence_pattern: null,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,      embed_urls: [],
      ticketing_url: null,

      is_rejected: false,
      rejection_reason: null,
      rejection_details: null,
    },
  ],
  count: 1,
  has_more: false,
};

beforeEach(() => {
  const store: Record<string, string> = {};
  const storageMock = {
    getItem: (key: string) => (key in store ? store[key] : null),
    setItem: (key: string, value: string) => {
      store[key] = value;
    },
    removeItem: (key: string) => {
      delete store[key];
    },
    clear: () => {
      Object.keys(store).forEach((key) => delete store[key]);
    },
  };

  Object.defineProperty(globalThis, 'localStorage', {
    value: storageMock,
    configurable: true,
  });

  storageMock.clear();
  clearEventListCache();
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2025-01-01T00:00:00Z'));
});

afterEach(() => {
  vi.useRealTimers();
  clearEventListCache();
});

describe('event list cache', () => {
  it('returns cached response when fresh', () => {
    writeEventListCache(EVENT_RESPONSE);

    const cached = readEventListCache();

    expect(cached).toEqual(EVENT_RESPONSE);
  });

  it('expires cached response after TTL', () => {
    writeEventListCache(EVENT_RESPONSE);

    vi.setSystemTime(new Date(Date.now() + EVENT_LIST_CACHE_TTL_MS + 1));

    const cached = readEventListCache();

    expect(cached).toBeNull();
  });
});
