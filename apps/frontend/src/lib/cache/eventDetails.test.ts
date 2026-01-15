import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import type { EventDetail } from '@/types/event';
import {
  clearEventDetailCache,
  fetchEventDetailsBatchCached,
  fetchEventDetailCached,
  getCachedEventDetail,
  invalidateEventDetailsByEntity,
  invalidateEventDetailsByTag,
  prefetchEventDetailsBatch,
  setCachedEventDetail,
  subscribeEventDetailInvalidation,
} from './eventDetails';
import { fetchEventDetail, fetchEventDetailsBatch } from '@/lib/api/events';

vi.mock('@/lib/api/events', () => ({
  fetchEventDetail: vi.fn(),
  fetchEventDetailsBatch: vi.fn(),
}));

const POSTER_ID = 'poster-1';
const POSTER_ID_2 = 'poster-2';
const EVENT_ID = 'event-1';
const DETAIL_TITLE = 'Sample Event';
const DETAIL_TITLE_2 = 'Another Event';
const SAMPLE_POSTER_PATH = 'storage/posters/sample.jpg';
const SAMPLE_POSTER_URL = 'https://example.com/poster.jpg';

type DetailOptions = {
  curatorId?: string;
  artistSlug?: string;
  performerId?: string | number;
  venueId?: string | number;
  cacheTags?: string[];
};

function createDetail(
  posterId: string,
  title: string = DETAIL_TITLE,
  options: DetailOptions = {}
): EventDetail {
  const detail: EventDetail = {
    poster: {
      poster_id: posterId,
      file_path: SAMPLE_POSTER_PATH,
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
      uploaded_by: null,
      compiled_pulse_script: null,
      curator: options.curatorId
        ? {
            curator_id: options.curatorId,
            display_name: 'Curator',
            avatar_url: null,
          }
        : undefined,
      artist_credits: options.artistSlug
        ? [
            {
              name: 'Artist',
              slug: options.artistSlug,
              role: 'Artwork',
            },
          ]
        : undefined,
    },
    event: {
      event_id: EVENT_ID,
      title,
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
    performers: options.performerId
      ? [
          {
            entity_id: options.performerId,
            name: 'Performer',
            entity_type: 'Musician',
            confidence: null,
            is_musical: true,
            description: null,
            event_role: null,
            social_media: null,
            google_places: null,
            spotify: null,
            soundcloud: null,
            google_kg: null,
            enriched_at: null,
          },
        ]
      : [],
    venue: options.venueId
      ? {
          entity_id: options.venueId,
          name: 'Venue',
          entity_type: 'Venue',
          confidence: null,
          is_musical: false,
          description: null,
          event_role: null,
          social_media: null,
          google_places: null,
          spotify: null,
          soundcloud: null,
          google_kg: null,
          enriched_at: null,
        }
      : null,
    poster_url: SAMPLE_POSTER_URL,
    poster_media: [],
  };
  if (options.cacheTags) {
    (detail as { cache_tags?: string[] }).cache_tags = options.cacheTags;
  }
  return detail;
}

const fetchEventDetailMock = vi.mocked(fetchEventDetail);
const fetchEventDetailsBatchMock = vi.mocked(fetchEventDetailsBatch);

beforeEach(() => {
  clearEventDetailCache();
  fetchEventDetailMock.mockReset();
  fetchEventDetailsBatchMock.mockReset();
});

afterEach(() => {
  clearEventDetailCache();
});

describe('event detail cache', () => {
  it('dedupes concurrent fetches for the same poster', async () => {
    const detail = createDetail(POSTER_ID);
    let resolvePromise: (value: EventDetail) => void = () => undefined;

    const pending = new Promise<EventDetail>((resolve) => {
      resolvePromise = resolve;
    });

    fetchEventDetailMock.mockReturnValueOnce(pending);

    const firstRequest = fetchEventDetailCached(POSTER_ID);
    const secondRequest = fetchEventDetailCached(POSTER_ID);

    expect(fetchEventDetailMock).toHaveBeenCalledTimes(1);

    resolvePromise(detail);

    await expect(firstRequest).resolves.toEqual(detail);
    await expect(secondRequest).resolves.toEqual(detail);
  });

  it('returns cached detail without refetching', async () => {
    const detail = createDetail(POSTER_ID);
    fetchEventDetailMock.mockResolvedValueOnce(detail);

    const first = await fetchEventDetailCached(POSTER_ID);
    const second = await fetchEventDetailCached(POSTER_ID);

    expect(first).toEqual(detail);
    expect(second).toEqual(detail);
    expect(fetchEventDetailMock).toHaveBeenCalledTimes(1);
  });

  it('stores batch results in cache', async () => {
    const detail = createDetail(POSTER_ID);
    const detail2 = createDetail(POSTER_ID_2, DETAIL_TITLE_2);

    fetchEventDetailsBatchMock.mockResolvedValueOnce({
      [POSTER_ID]: detail,
      [POSTER_ID_2]: detail2,
    });

    await prefetchEventDetailsBatch([POSTER_ID, POSTER_ID_2]);

    expect(getCachedEventDetail(POSTER_ID)).toEqual(detail);
    expect(getCachedEventDetail(POSTER_ID_2)).toEqual(detail2);
  });

  it('uses cached batch details without refetching', async () => {
    const detail = createDetail(POSTER_ID);
    setCachedEventDetail(POSTER_ID, detail);

    const result = await fetchEventDetailsBatchCached([POSTER_ID]);

    expect(result[POSTER_ID]).toEqual(detail);
    expect(fetchEventDetailsBatchMock).not.toHaveBeenCalled();
  });

  it('dedupes concurrent batch fetches with the same poster ids', async () => {
    const detail = createDetail(POSTER_ID);
    let resolvePromise: (value: Record<string, EventDetail>) => void = () => undefined;

    const pending = new Promise<Record<string, EventDetail>>((resolve) => {
      resolvePromise = resolve;
    });

    fetchEventDetailsBatchMock.mockReturnValueOnce(pending);

    const firstRequest = fetchEventDetailsBatchCached([POSTER_ID]);
    const secondRequest = fetchEventDetailsBatchCached([POSTER_ID]);

    expect(fetchEventDetailsBatchMock).toHaveBeenCalledTimes(1);

    resolvePromise({ [POSTER_ID]: detail });

    await expect(firstRequest).resolves.toEqual({ [POSTER_ID]: detail });
    await expect(secondRequest).resolves.toEqual({ [POSTER_ID]: detail });
  });

  it('skips prefetch when poster ids are already in flight', async () => {
    const detail = createDetail(POSTER_ID);
    let resolvePromise: (value: Record<string, EventDetail>) => void = () => undefined;

    const pending = new Promise<Record<string, EventDetail>>((resolve) => {
      resolvePromise = resolve;
    });

    fetchEventDetailsBatchMock.mockReturnValueOnce(pending);

    const inFlight = fetchEventDetailsBatchCached([POSTER_ID]);
    await prefetchEventDetailsBatch([POSTER_ID]);

    expect(fetchEventDetailsBatchMock).toHaveBeenCalledTimes(1);

    resolvePromise({ [POSTER_ID]: detail });

    await expect(inFlight).resolves.toEqual({ [POSTER_ID]: detail });
  });

  it('reuses in-flight batch result for single detail fetches', async () => {
    const detail = createDetail(POSTER_ID);
    let resolvePromise: (value: Record<string, EventDetail>) => void = () => undefined;

    const pending = new Promise<Record<string, EventDetail>>((resolve) => {
      resolvePromise = resolve;
    });

    fetchEventDetailsBatchMock.mockReturnValueOnce(pending);

    const batchRequest = fetchEventDetailsBatchCached([POSTER_ID]);
    const detailRequest = fetchEventDetailCached(POSTER_ID);

    expect(fetchEventDetailMock).not.toHaveBeenCalled();

    resolvePromise({ [POSTER_ID]: detail });

    await expect(batchRequest).resolves.toEqual({ [POSTER_ID]: detail });
    await expect(detailRequest).resolves.toEqual(detail);
  });

  it('keeps cached detail when already present', () => {
    const detail = createDetail(POSTER_ID);
    setCachedEventDetail(POSTER_ID, detail);

    const cached = getCachedEventDetail(POSTER_ID);
    expect(cached).toEqual(detail);
  });

  it('stores auth-scoped details separately from public cache', async () => {
    const publicDetail = createDetail(POSTER_ID, 'Public Event');
    const privateDetail = createDetail(POSTER_ID, 'Private Event');

    fetchEventDetailMock
      .mockResolvedValueOnce(publicDetail)
      .mockResolvedValueOnce(privateDetail);

    const publicResult = await fetchEventDetailCached(POSTER_ID);
    const privateResult = await fetchEventDetailCached(POSTER_ID, 'token-123');

    expect(publicResult).toEqual(publicDetail);
    expect(privateResult).toEqual(privateDetail);
    expect(fetchEventDetailMock).toHaveBeenCalledTimes(2);
    expect(getCachedEventDetail(POSTER_ID)).toEqual(publicDetail);
    expect(getCachedEventDetail(POSTER_ID, 'token-123')).toEqual(privateDetail);
  });

  it('invalidates cached details by entity tag and notifies subscribers', () => {
    const detail = createDetail(POSTER_ID, DETAIL_TITLE, { curatorId: 'curator-1' });
    setCachedEventDetail(POSTER_ID, detail);

    const listener = vi.fn();
    const unsubscribe = subscribeEventDetailInvalidation(listener);

    const invalidated = invalidateEventDetailsByEntity('curator', 'curator-1');

    expect(getCachedEventDetail(POSTER_ID)).toBeNull();
    expect(invalidated).toEqual(expect.arrayContaining([POSTER_ID]));
    expect(listener).toHaveBeenCalledWith(expect.arrayContaining([POSTER_ID]));

    unsubscribe();
  });

  it('invalidates cached details using explicit cache tags', () => {
    const detail = createDetail(POSTER_ID, DETAIL_TITLE, { cacheTags: ['custom:1'] });
    setCachedEventDetail(POSTER_ID, detail);

    const invalidated = invalidateEventDetailsByTag('custom:1');

    expect(getCachedEventDetail(POSTER_ID)).toBeNull();
    expect(invalidated).toEqual(expect.arrayContaining([POSTER_ID]));
  });
});
