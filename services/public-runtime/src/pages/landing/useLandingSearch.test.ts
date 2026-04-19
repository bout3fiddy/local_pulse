import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingSearch, useLandingEventFilters } from './useLandingSearch';
import type { LandingSearchState } from './useLandingSearch';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import { PAST_EVENTS_TAB, type FilterTab } from '@/components/EventFilterTabs';
import type { EventSummary } from '@localpulse/api-contracts';
import { buildLandingEvent, buildLandingEventsResponse } from '@/test-utils/landing';

const mockSearchEvents = vi.fn();

vi.mock('@/lib/api', () => ({
  searchEvents: (args: {
    query: string;
    limit: number;
    time_intent?: 'today' | 'weekend';
    city?: string;
    timezone?: string;
  }) =>
    mockSearchEvents(args),
}));

const flushPromises = async () => {
  await Promise.resolve();
  await Promise.resolve();
};

describe('useLandingSearch', () => {
  beforeEach(() => {
    mockSearchEvents.mockReset();
  });

  it('only searches after submit', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));
    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('art');
    expect(search.searchActive()).toBe(false);
    expect(mockSearchEvents).not.toHaveBeenCalled();

    search.handleSearchSubmit();
    expect(search.searchActive()).toBe(true);

    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('clears search state on clear', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('design');
    search.handleSearchSubmit();
    search.handleSearchClear();

    expect(search.searchQuery()).toBe('');
    expect(search.searchSubmittedQuery()).toBe('');
    expect(search.searchActive()).toBe(false);
    expect(search.searchResults().length).toBe(0);

    dispose();
  });

  it('tracks submitted query separately from the input value', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('art');
    expect(search.searchSubmittedQuery()).toBe('');

    search.handleSearchSubmit();
    await flushPromises();
    expect(search.searchSubmittedQuery()).toBe('art');

    // Editing the input shouldn't change the "active" query until submit.
    search.handleSearchInput('music');
    expect(search.searchQuery()).toBe('music');
    expect(search.searchSubmittedQuery()).toBe('art');

    search.handleSearchSubmit();
    await flushPromises();
    expect(search.searchSubmittedQuery()).toBe('music');

    dispose();
  });

  it('surfaces the configured error copy on failure', async () => {
    mockSearchEvents.mockRejectedValue(new Error('boom'));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('music');
    search.handleSearchSubmit();

    await flushPromises();

    expect(search.searchError()).toBe(SEARCH_ERROR_MESSAGE);

    dispose();
  });

  it('keeps existing results while a new search is in flight', async () => {
    const firstResult = buildLandingEvent('1');
    const nextResult = buildLandingEvent('2');
    let resolveNext: ((value: { events: EventSummary[]; count: number; has_more: boolean }) => void) | null = null;

    mockSearchEvents
      .mockResolvedValueOnce(buildLandingEventsResponse([firstResult]))
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveNext = resolve;
          })
      );

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();

    expect(search.searchResults()).toEqual([firstResult]);

    search.handleSearchInput('music');
    search.handleSearchSubmit();

    expect(search.searchLoading()).toBe(true);
    expect(search.searchResults()).toEqual([firstResult]);

    resolveNext!(buildLandingEventsResponse([nextResult]));
    await flushPromises();

    expect(search.searchResults()).toEqual([nextResult]);

    dispose();
  });

  it('toggles search animation after results arrive', async () => {
    vi.useFakeTimers();
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchInput('design');
    search.handleSearchSubmit();
    await flushPromises();

    expect(search.searchAnimating()).toBe(true);

    vi.advanceTimersByTime(SEARCH_RESULTS_ANIMATION_DURATION_MS);
    await flushPromises();

    expect(search.searchAnimating()).toBe(false);

    dispose();
    vi.useRealTimers();
  });

  it('allows filter-only searches (time intent) without a text query', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    search.handleSearchTimeIntentChange('today');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: '', time_intent: 'today', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('includes city context in API search when no explicit search city is set', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({
        cityContextCity: () => 'Amsterdam',
      });
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', city: 'Amsterdam', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('re-runs active search when city context changes and no explicit city filter is set', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let setCityContext!: (value: string | null) => void;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [cityContextCity, setValue] = createSignal<string | null>('Amsterdam');
      setCityContext = setValue;
      search = useLandingSearch({ cityContextCity });
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();
    expect(mockSearchEvents).toHaveBeenCalledTimes(1);

    setCityContext('Berlin');
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(2);
    expect(mockSearchEvents).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: 'art', city: 'Berlin', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('clears an active filter-only search when the last quick filter is deselected', async () => {
    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([]));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({});
    });

    // Submit a filter-only search.
    search.handleSearchTimeIntentChange('today');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(1);

    // Deselecting the last filter should clear the active search instead of
    // triggering an invalid `{ query: '' }` request.
    search.handleSearchTimeIntentChange(null);
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(1);
    expect(search.searchActive()).toBe(false);
    expect(search.searchSubmittedQuery()).toBe('');
    expect(search.searchResults()).toEqual([]);

    dispose();
  });
});

// --- Event filter tests (merged from useLandingEventFilters) ---

function buildMockSearchState(overrides: Partial<LandingSearchState> = {}): LandingSearchState {
  return {
    searchActive: () => false,
    searchQuery: () => '',
    searchSubmittedQuery: () => '',
    searchResults: () => [],
    searchLoading: () => false,
    searchAnimating: () => false,
    searchError: () => null,
    searchReady: () => false,
    searchTimeIntent: () => null,
    handleSearchTimeIntentChange: () => {},
    searchCity: () => null,
    searchCityOptions: () => [],
    handleSearchCityChange: () => {},
    handleSearchInput: () => {},
    handleSearchClear: () => {},
    handleSearchSubmit: () => {},
    handleSearchRetry: () => {},
    ...overrides,
  };
}

describe('useLandingEventFilters', () => {
  it('uses unpluralized formatEventType output as tab labels', () => {
    createRoot((dispose) => {
      const networking = {
        ...buildLandingEvent('n-1', 'Networking Night', '2099-01-01T20:00:00Z'),
        event_type: 'networking',
      };
      const gathering = {
        ...buildLandingEvent('g-1', 'Community Gathering', '2099-01-01T20:00:00Z'),
        event_type: 'gathering',
      };
      const liveMusic = {
        ...buildLandingEvent('m-1', 'Jazz Night', '2099-01-01T20:00:00Z'),
        event_type: 'live_music',
      };

      const [baselineEvents] = createSignal([networking, gathering, liveMusic]);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());

      const search = buildMockSearchState();

      const filters = useLandingEventFilters(search, {
        baselineEvents,
        cityContextSlug: () => null,
        activeTab,
        likedPosterIds,
        maxEventTypeTabs: 4,
      });

      const labels = filters.topEventTypeTabs().map((tab) => tab.label);
      expect(labels).toContain('Networking');
      expect(labels).toContain('Gathering');
      expect(labels).toContain('Live Music');
      // Must NOT contain pluralized forms
      expect(labels).not.toContain('Networkings');
      expect(labels).not.toContain('Gatherings');
      expect(labels).not.toContain('Live Musics');

      dispose();
    });
  });

  it('uses search results as source events and applies likes filtering', () => {
    createRoot((dispose) => {
      const searchMusic = {
        ...buildLandingEvent('search-1', 'Search Music', '2099-01-01T20:00:00Z'),
        event_type: 'live_music',
      };
      const searchArt = {
        ...buildLandingEvent('search-2', 'Search Art', '2099-02-01T20:00:00Z'),
        event_type: 'exhibition',
      };

      const [baselineEvents] = createSignal([buildLandingEvent('baseline-1')]);
      const [activeTab] = createSignal<FilterTab>('likes');
      const [likedPosterIds] = createSignal(new Set(['search-1']));

      const search = buildMockSearchState({
        searchActive: () => true,
        searchResults: () => [searchMusic, searchArt],
      });

      const filters = useLandingEventFilters(search, {
        baselineEvents,
        cityContextSlug: () => null,
        activeTab,
        likedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.sourceEvents().map((event) => event.poster_id)).toEqual([
        'search-1',
        'search-2',
      ]);
      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(['search-1']);
      expect(filters.topEventTypeTabs().map((tab) => tab.label)).toContain('Live Music');

      dispose();
    });
  });

  it('shows only past events when Past Events tab is active', () => {
    createRoot((dispose) => {
      const pastEvent = {
        ...buildLandingEvent('past-1', 'Past Event', '2000-01-01T20:00:00Z'),
        event_type: 'archive',
      };
      const upcomingEvent = {
        ...buildLandingEvent('future-1', 'Future Event', '2099-01-01T20:00:00Z'),
        event_type: 'live_music',
      };

      const [baselineEvents] = createSignal([pastEvent, upcomingEvent]);
      const [activeTab] = createSignal<FilterTab>(PAST_EVENTS_TAB);
      const [likedPosterIds] = createSignal(new Set<string>());

      const search = buildMockSearchState();

      const filters = useLandingEventFilters(search, {
        baselineEvents,
        cityContextSlug: () => null,
        activeTab,
        likedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(['past-1']);
      expect(filters.topEventTypeTabs().map((tab) => tab.type)).toEqual(['live_music']);

      dispose();
    });
  });

  it('applies city context filtering to baseline source events', () => {
    createRoot((dispose) => {
      const amsterdamEvent = {
        ...buildLandingEvent('city-1', 'Amsterdam Event', '2099-01-01T20:00:00Z'),
        venue_city: 'Amsterdam',
      };
      const utrechtEvent = {
        ...buildLandingEvent('city-2', 'Utrecht Event', '2099-01-01T20:00:00Z'),
        venue_city: 'Utrecht',
      };

      const [baselineEvents] = createSignal([amsterdamEvent, utrechtEvent]);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());

      const search = buildMockSearchState();

      const filters = useLandingEventFilters(search, {
        baselineEvents,
        cityContextSlug: () => 'amsterdam',
        activeTab,
        likedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.sourceEvents().map((event) => event.poster_id)).toEqual(['city-1']);
      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(['city-1']);

      dispose();
    });
  });

});
