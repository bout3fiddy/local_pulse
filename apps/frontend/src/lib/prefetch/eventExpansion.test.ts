import { describe, expect, it, vi } from 'vitest';
import { createEventHoverPrefetcher } from './eventExpansion';
import type { EventSummary } from '@/types/event';
import type { PrefetchConnectionInfo } from './network';

const buildEvent = (posterId: string): EventSummary => ({
  poster_id: posterId,
  title: `Event ${posterId}`,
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
  poster_url: `/api/posters/${posterId}.jpg`,
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

describe('createEventHoverPrefetcher', () => {
  it('prefetches expansion chunk and details on hover', () => {
    const prefetchDetail = vi.fn().mockResolvedValue(undefined);
    const loadExpansionChunk = vi.fn().mockResolvedValue(undefined);
    const getConnection = vi.fn(() => ({ effectiveType: '4g' }) as PrefetchConnectionInfo);
    const shouldPrefetchFn = vi.fn(() => true);

    const handler = createEventHoverPrefetcher({
      isBrowser: true,
      prefetchDetail,
      loadExpansionChunk,
      getConnection,
      shouldPrefetch: shouldPrefetchFn,
      enableSpotifyPrewarm: false,
    });

    const event = buildEvent('poster-1');
    handler(event);

    expect(loadExpansionChunk).toHaveBeenCalledTimes(1);
    expect(prefetchDetail).toHaveBeenCalledWith('poster-1');
  });

  it('dedupes repeated hover for the same event', () => {
    const prefetchDetail = vi.fn().mockResolvedValue(undefined);
    const loadExpansionChunk = vi.fn().mockResolvedValue(undefined);

    const handler = createEventHoverPrefetcher({
      isBrowser: true,
      prefetchDetail,
      loadExpansionChunk,
      getConnection: () => ({ effectiveType: '4g' }) as PrefetchConnectionInfo,
      shouldPrefetch: () => true,
      enableSpotifyPrewarm: false,
    });

    const event = buildEvent('poster-1');
    handler(event);
    handler(event);

    expect(loadExpansionChunk).toHaveBeenCalledTimes(1);
    expect(prefetchDetail).toHaveBeenCalledTimes(1);
  });

  it('skips prefetch when network conditions disallow it', () => {
    const prefetchDetail = vi.fn().mockResolvedValue(undefined);
    const loadExpansionChunk = vi.fn().mockResolvedValue(undefined);

    const handler = createEventHoverPrefetcher({
      isBrowser: true,
      prefetchDetail,
      loadExpansionChunk,
      getConnection: () => null,
      shouldPrefetch: () => false,
      enableSpotifyPrewarm: false,
    });

    handler(buildEvent('poster-1'));

    expect(loadExpansionChunk).not.toHaveBeenCalled();
    expect(prefetchDetail).not.toHaveBeenCalled();
  });

  it('skips prefetch when not running in the browser', () => {
    const prefetchDetail = vi.fn().mockResolvedValue(undefined);
    const loadExpansionChunk = vi.fn().mockResolvedValue(undefined);

    const handler = createEventHoverPrefetcher({
      isBrowser: false,
      prefetchDetail,
      loadExpansionChunk,
      getConnection: () => ({ effectiveType: '4g' }) as PrefetchConnectionInfo,
      shouldPrefetch: () => true,
      enableSpotifyPrewarm: false,
    });

    handler(buildEvent('poster-1'));

    expect(loadExpansionChunk).not.toHaveBeenCalled();
    expect(prefetchDetail).not.toHaveBeenCalled();
  });
});
