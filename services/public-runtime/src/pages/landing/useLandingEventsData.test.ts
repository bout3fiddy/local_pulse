import { createRoot } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { gateLoadMoreWhenSearching, useLandingEventsData } from './useLandingEventsData';
import type { EventsResponse } from '@localpulse/api-contracts';

const fetchEventsMock = vi.fn();
const readEventListCacheMock = vi.fn();
const writeEventListCacheMock = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number; cursor?: string }) => fetchEventsMock(args),
}));

vi.mock('@/lib/cache/eventListCache', () => ({
  readEventListCache: () => readEventListCacheMock(),
  writeEventListCache: (...args: unknown[]) => writeEventListCacheMock(...args),
}));

function buildResponse(
  titles: string[],
  extras: { has_more?: boolean; next_cursor?: string | null } = {},
): EventsResponse {
  return {
    events: titles.map((title, i) => ({
      poster_id: `${title}-${i + 1}`,
      title,
      schedule: null,
      event_datetime: null,
      event_datetimes: null,
      venue_name: null,
      venue_city: null,
      venue_maps_url: null,
      performers: null,
      pricing: null,
      tags: null,
      event_type: null,
      poster_url: `/api/posters/${i + 1}.jpg`,
      poster_media: [],
      is_recurring: false,
      recurrence_pattern: null,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      embed_urls: [],
      ticketing_url: null,
      is_rejected: false,
      rejection_reason: null,
      rejection_details: null,
    })),
    count: titles.length,
    has_more: extras.has_more ?? false,
    next_cursor: extras.next_cursor ?? null,
  };
}

describe('useLandingEventsData', () => {
  beforeEach(() => {
    fetchEventsMock.mockReset();
    readEventListCacheMock.mockReset();
    writeEventListCacheMock.mockReset();
  });

  it('returns empty events array before data loads', () => {
    fetchEventsMock.mockReturnValue(new Promise(() => {}));
    readEventListCacheMock.mockReturnValue(null);

    createRoot((dispose) => {
      const { events } = useLandingEventsData(true);
      expect(events()).toEqual([]);
      dispose();
    });
  });

  it('returns events once fetch resolves', async () => {
    const response = buildResponse(['Event A', 'Event B']);
    fetchEventsMock.mockResolvedValue(response);
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });
      expect(events()[0].title).toBe('Event A');
      dispose();
    });
  });

  it('uses cached events as initial value when available', () => {
    const cached = buildResponse(['Cached Event']);
    readEventListCacheMock.mockReturnValue(cached);
    fetchEventsMock.mockReturnValue(new Promise(() => {}));

    createRoot((dispose) => {
      const { events } = useLandingEventsData(true);
      expect(events().length).toBe(1);
      expect(events()[0].title).toBe('Cached Event');
      dispose();
    });
  });

  it('writes to cache after first-page fetch', async () => {
    const response = buildResponse(['Event A']);
    fetchEventsMock.mockResolvedValue(response);
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });
      expect(writeEventListCacheMock).toHaveBeenCalledWith(response);
      dispose();
    });
  });

  it('fetches the first page without an explicit limit', async () => {
    // The backend's `/api/events` no longer applies a default page
    // size, so the chip count and grid count are guaranteed to agree
    // for any user. The hook stops asking for a page size up-front;
    // load-more pages still pass the per-page limit when the server
    // does flip `has_more=true`.
    fetchEventsMock.mockResolvedValue(buildResponse([]));
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(fetchEventsMock).toHaveBeenCalled();
      });
      // Mock wrapper passes through whatever `fetchEvents` received;
      // the hook calls `fetchEvents()` with no args (default `{}`).
      const firstArgs = fetchEventsMock.mock.calls[0];
      expect(firstArgs[0]).toBeUndefined();
      dispose();
    });
  });

  it('appends additional pages via loadMore when the server advertises has_more', async () => {
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A', 'B'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockResolvedValueOnce(
        buildResponse(['C', 'D'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, hasMore, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });
      expect(hasMore()).toBe(true);

      loadMore();
      await vi.waitFor(() => {
        expect(events().length).toBe(4);
      });
      expect(hasMore()).toBe(false);
      expect(fetchEventsMock).toHaveBeenNthCalledWith(2, {
        limit: 50,
        cursor: 'NTA',
      });

      dispose();
    });
  });

  it('no-ops loadMore when hasMore is false', async () => {
    fetchEventsMock.mockResolvedValue(
      buildResponse(['Only'], { has_more: false, next_cursor: null }),
    );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });
      loadMore();
      loadMore();
      // Only the initial fetch — no cursor calls issued.
      expect(fetchEventsMock).toHaveBeenCalledTimes(1);
      dispose();
    });
  });

  it('dedupes poster_id collisions between pages', async () => {
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['Shared'], { has_more: true, next_cursor: 'X' }),
      )
      .mockResolvedValueOnce(
        buildResponse(['Shared', 'Fresh'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });
      loadMore();
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });
      expect(events().map((e) => e.poster_id)).toEqual(['Shared-1', 'Fresh-2']);
      dispose();
    });
  });

  // Regression (Codex P2 on PR #138): a rejected refetch must not
  // bump the generation counter or reset accumulated state — with
  // `initialValue` seeding, the previous payload remains accessible
  // even after the refetch errors, so treating the cached value as a
  // fresh page would cancel any in-flight loadMore whose rows the
  // user just paginated to.
  it('preserves state + in-flight loadMore when a refetch errors', async () => {
    let resolveLoadMore: ((value: ReturnType<typeof buildResponse>) => void) | null = null;
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A1', 'A2'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveLoadMore = resolve;
          }),
      )
      .mockRejectedValueOnce(new Error('refetch boom'));
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, refetch, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });

      loadMore();
      expect(resolveLoadMore).not.toBeNull();

      refetch();
      await vi.waitFor(() => {
        expect(fetchEventsMock).toHaveBeenCalledTimes(3);
      });

      resolveLoadMore!(
        buildResponse(['A3'], { has_more: false, next_cursor: null }),
      );
      await vi.waitFor(() => {
        expect(events().map((e) => e.title)).toEqual(['A1', 'A2', 'A3']);
      });
      dispose();
    });
  });

  // Regression (Codex P1 on PR #138 v3): after a refetch wins the
  // race, the in-flight loadMore's `.finally` must still clear
  // `isLoadingMore`. Otherwise the signal stays true forever and
  // every subsequent loadMore gate early-exits, deadlocking infinite
  // scroll.
  it('clears isLoadingMore even when the response is discarded as stale', async () => {
    let resolveStale: ((value: ReturnType<typeof buildResponse>) => void) | null = null;
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A1', 'A2'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveStale = resolve;
          }),
      )
      .mockResolvedValueOnce(
        buildResponse(['B1', 'B2'], { has_more: true, next_cursor: 'NEXT' }),
      )
      .mockResolvedValueOnce(
        buildResponse(['B3'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, isLoadingMore, refetch, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });

      loadMore();
      expect(isLoadingMore()).toBe(true);

      refetch();
      await vi.waitFor(() => {
        expect(events().map((e) => e.title)).toEqual(['B1', 'B2']);
      });

      // Stale response resolves — must still clear isLoadingMore.
      resolveStale!(buildResponse([], { has_more: false, next_cursor: null }));
      await vi.waitFor(() => {
        expect(isLoadingMore()).toBe(false);
      });

      // Next loadMore must actually fire (not be blocked by stuck flag).
      loadMore();
      await vi.waitFor(() => {
        expect(events().map((e) => e.title)).toEqual(['B1', 'B2', 'B3']);
      });
      dispose();
    });
  });

  // Regression (Cursor Low on PR #138): a refetch() that resolves
  // while a loadMore is still in flight must not let the stale
  // second-page response append onto the freshly-reset list.
  it('discards in-flight loadMore responses after refetch resets state', async () => {
    let resolveLoadMore: ((value: ReturnType<typeof buildResponse>) => void) | null = null;
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A1', 'A2'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveLoadMore = resolve;
          }),
      )
      .mockResolvedValueOnce(
        buildResponse(['B1', 'B2'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, refetch, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });

      loadMore();
      // In-flight; not yet resolved.
      expect(resolveLoadMore).not.toBeNull();

      refetch();
      await vi.waitFor(() => {
        expect(events().map((e) => e.title)).toEqual(['B1', 'B2']);
      });

      // Now resolve the stale loadMore — it must be dropped.
      resolveLoadMore!(
        buildResponse(['STALE1', 'STALE2'], {
          has_more: true,
          next_cursor: 'STALE',
        }),
      );
      await Promise.resolve();
      await Promise.resolve();

      expect(events().map((e) => e.title)).toEqual(['B1', 'B2']);
      dispose();
    });
  });

  // Regression (Codex P1 on PR #138 v3): the shouldAutoLoadMoreForCity
  // effect re-fires whenever isLoadingMore transitions. If loadMore
  // rejects, hasMore/cursor stay put and isLoadingMore flips back to
  // false — without a latched error signal, the effect would spin.
  // The hook exposes `loadMoreError` so consumers can gate retries.
  it('latches loadMoreError on failure and clears it on refetch', async () => {
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockRejectedValueOnce(new Error('network error'))
      .mockResolvedValueOnce(
        buildResponse(['B'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, loadMore, loadMoreError, refetch } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });
      expect(loadMoreError()).toBeNull();

      loadMore();
      await vi.waitFor(() => {
        expect(loadMoreError()).not.toBeNull();
      });

      refetch();
      await vi.waitFor(() => {
        expect(events().map((e) => e.title)).toEqual(['B']);
      });
      expect(loadMoreError()).toBeNull();
      dispose();
    });
  });

  it('clears loadMoreError on the next successful loadMore', async () => {
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockRejectedValueOnce(new Error('network error'))
      .mockResolvedValueOnce(
        buildResponse(['B'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, loadMore, loadMoreError } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });

      loadMore();
      await vi.waitFor(() => {
        expect(loadMoreError()).not.toBeNull();
      });

      loadMore();
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });
      expect(loadMoreError()).toBeNull();
      dispose();
    });
  });

  it('preserves referential identity of head rows when appending', async () => {
    fetchEventsMock
      .mockResolvedValueOnce(
        buildResponse(['A'], { has_more: true, next_cursor: 'NTA' }),
      )
      .mockResolvedValueOnce(
        buildResponse(['B'], { has_more: false, next_cursor: null }),
      );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events, loadMore } = useLandingEventsData(true);
      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });
      const headBefore = events()[0];
      loadMore();
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });
      // Same object reference — this is what lets the pagination hook's
      // prefix-append detection preserve visibleCount across appends.
      expect(events()[0]).toBe(headBefore);
      dispose();
    });
  });
});

// Regression (Codex P2 on PR #138): the baseline-feed loadMore must
// not fire while the user is searching — otherwise the pagination
// hook on the search result set advances baseline state in the
// background, and clearing search jumps to a deeper preloaded feed.
describe('gateLoadMoreWhenSearching', () => {
  it('calls loadMore when search is inactive', () => {
    const loadMore = vi.fn();
    const gated = gateLoadMoreWhenSearching(() => false, loadMore);
    gated();
    expect(loadMore).toHaveBeenCalledTimes(1);
  });

  it('suppresses loadMore while search is active', () => {
    const loadMore = vi.fn();
    const gated = gateLoadMoreWhenSearching(() => true, loadMore);
    gated();
    gated();
    expect(loadMore).not.toHaveBeenCalled();
  });

  it('re-reads the search flag on each invocation', () => {
    const loadMore = vi.fn();
    let active = true;
    const gated = gateLoadMoreWhenSearching(() => active, loadMore);
    gated();
    expect(loadMore).not.toHaveBeenCalled();
    active = false;
    gated();
    expect(loadMore).toHaveBeenCalledTimes(1);
  });
});
