import { describe, expect, it } from 'vitest';
import type { EventSummary } from '@localpulse/api-contracts';
import { buildEventSlug, parseEventSlug } from '@localpulse/api-contracts';
import {
  createCitySlug,
  createEventPath,
  getPosterIdFromSlug,
  getUrlEventCitySlug,
  getUrlEventSlug,
  getUrlHash,
  isAuthCallbackHash,
  openEventHash,
} from './eventSlug';

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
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
  poster_url: '/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,  embed_urls: [],
  ticketing_url: null,

  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

describe('eventSlug', () => {
  it('ignores auth callback hashes', () => {
    const originalHash = window.location.hash;
    window.location.hash = '#access_token=token&token_type=bearer';

    expect(getUrlHash()).toBe('');

    window.location.hash = originalHash;
  });

  it('returns event hashes as-is', () => {
    const originalHash = window.location.hash;
    window.location.hash = '#amsterdam-show--123e4567-e89b-12d3-a456-426614174000';

    expect(getUrlHash()).toBe('amsterdam-show--123e4567-e89b-12d3-a456-426614174000');

    window.location.hash = originalHash;
  });

  it('falls back to bootstrap hash when history integration strips fragments', () => {
    const originalHash = window.location.hash;
    window.location.hash = '';
    (window as Window & { __LP_BOOTSTRAP_HASH__?: string }).__LP_BOOTSTRAP_HASH__ =
      '#amsterdam-show--123e4567-e89b-12d3-a456-426614174000';

    expect(getUrlHash()).toBe('amsterdam-show--123e4567-e89b-12d3-a456-426614174000');
    expect((window as Window & { __LP_BOOTSTRAP_HASH__?: string }).__LP_BOOTSTRAP_HASH__).toBeUndefined();

    window.location.hash = originalHash;
  });

  it('detects auth hash markers', () => {
    expect(isAuthCallbackHash('access_token=token')).toBe(true);
    expect(isAuthCallbackHash('slug--123e4567-e89b-12d3-a456-426614174000')).toBe(false);
  });

  it('does not throw for malformed encoded event paths', () => {
    history.replaceState({}, '', '/events/e/%E0%A4%A/');

    expect(getUrlEventSlug()).toBe('');
  });

  it('extracts city slug from event path', () => {
    history.replaceState({}, '', '/events/amsterdam/e/test-event--poster-1/');

    expect(getUrlEventCitySlug()).toBe('amsterdam');
  });

  it('normalizes display names into city slugs', () => {
    expect(createCitySlug('New York')).toBe('new-york');
    expect(createCitySlug('3511 BD Utrecht')).toBe('utrecht');
  });

  it('normalizes postal-prefixed venue_city when building event paths', () => {
    const path = createEventPath({
      ...BASE_EVENT,
      venue_city: '3511 BD Utrecht',
    });

    expect(path).toBe('/events/utrecht/e/test-event--poster-1');
  });

  it('normalizes unicode postal-prefixed venue_city when building event paths', () => {
    const path = createEventPath({
      ...BASE_EVENT,
      venue_city: 'ÖL Utrecht',
    });

    expect(path).toBe('/events/utrecht/e/test-event--poster-1');
  });

  it('does not inherit city context when opening no-city events', () => {
    history.replaceState({}, '', '/cities/amsterdam/');

    openEventHash('no-city-event--poster-1', {
      ...BASE_EVENT,
      venue_city: null,
    });

    expect(window.location.pathname).toBe('/events/e/no-city-event--poster-1');
    history.replaceState({}, '', '/');
  });

  it('regression: frontend parser consumes backend-produced slug', () => {
    // Backend `buildEventSlug` (from `@localpulse/api-contracts`) is the
    // exact function publish uses when persisting canonical event URLs.
    // The frontend parser MUST round-trip that output without drift.
    const backendSlug = buildEventSlug(
      'Summer Fest Night',
      '123e4567-e89b-12d3-a456-426614174000',
    );
    expect(backendSlug).toBe(
      'summer-fest-night--123e4567-e89b-12d3-a456-426614174000',
    );

    const { base_slug, poster_suffix } = parseEventSlug(backendSlug);
    expect(base_slug).toBe('summer-fest-night');
    expect(poster_suffix).toBe('123e4567-e89b-12d3-a456-426614174000');

    // The low-level poster-id extractor agrees.
    expect(getPosterIdFromSlug(backendSlug)).toBe(
      '123e4567-e89b-12d3-a456-426614174000',
    );
  });
});
