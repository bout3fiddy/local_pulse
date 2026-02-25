import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it } from 'vitest';
import { PAST_EVENTS_TAB, type FilterTab } from '@/components/EventFilterTabs';
import type { EventSummary } from '@/types/event';
import { buildLandingEvent } from '@/test-utils/landing';
import { useLandingEventFilters } from './useLandingEventFilters';

describe('useLandingEventFilters', () => {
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
      const [searchActive] = createSignal(true);
      const [searchResults] = createSignal([searchMusic, searchArt]);
      const [cityContextSlug] = createSignal<string | null>(null);
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('likes');
      const [likedPosterIds] = createSignal(new Set(['search-1']));

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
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
      const [searchActive] = createSignal(false);
      const [searchResults] = createSignal<EventSummary[]>([]);
      const [cityContextSlug] = createSignal<string | null>(null);
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>(PAST_EVENTS_TAB);
      const [likedPosterIds] = createSignal(new Set<string>());

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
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
      const [searchActive] = createSignal(false);
      const [searchResults] = createSignal<EventSummary[]>([]);
      const [cityContextSlug] = createSignal<string | null>('amsterdam');
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
        activeTab,
        likedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.sourceEvents().map((event) => event.poster_id)).toEqual(['city-1']);
      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(['city-1']);

      dispose();
    });
  });

  it('excludes featured poster IDs from browse results when exclusion is enabled', () => {
    createRoot((dispose) => {
      const featuredEvent = {
        ...buildLandingEvent('featured-1', 'Featured Event', '2099-01-01T20:00:00Z'),
        event_type: 'live_music',
      };
      const browseEvent = {
        ...buildLandingEvent('browse-1', 'Browse Event', '2099-02-01T20:00:00Z'),
        event_type: 'theatre',
      };

      const [baselineEvents] = createSignal([featuredEvent, browseEvent]);
      const [searchActive] = createSignal(false);
      const [searchResults] = createSignal<EventSummary[]>([]);
      const [cityContextSlug] = createSignal<string | null>(null);
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());
      const [featuredPosterIds] = createSignal(new Set(['featured-1']));
      const [excludeFeaturedPosterIds] = createSignal(true);

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
        activeTab,
        likedPosterIds,
        featuredPosterIds,
        excludeFeaturedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.sourceEvents().map((event) => event.poster_id)).toEqual([
        'featured-1',
        'browse-1',
      ]);
      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(['browse-1']);

      dispose();
    });
  });

  it('keeps featured poster IDs in search results when exclusion is disabled', () => {
    createRoot((dispose) => {
      const featuredSearchEvent = {
        ...buildLandingEvent('featured-1', 'Featured Search Event', '2099-01-01T20:00:00Z'),
        event_type: 'live_music',
      };
      const searchEvent = {
        ...buildLandingEvent('search-3', 'Search Event', '2099-02-01T20:00:00Z'),
        event_type: 'theatre',
      };

      const [baselineEvents] = createSignal<EventSummary[]>([]);
      const [searchActive] = createSignal(true);
      const [searchResults] = createSignal([featuredSearchEvent, searchEvent]);
      const [cityContextSlug] = createSignal<string | null>(null);
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());
      const [featuredPosterIds] = createSignal(new Set(['featured-1']));
      const [excludeFeaturedPosterIds] = createSignal(false);

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
        activeTab,
        likedPosterIds,
        featuredPosterIds,
        excludeFeaturedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual([
        'featured-1',
        'search-3',
      ]);

      dispose();
    });
  });

  it('keeps featured IDs in browse results when dedupe would remove pagination', () => {
    createRoot((dispose) => {
      const events = Array.from({ length: 25 }, (_, index) => ({
        ...buildLandingEvent(`event-${index + 1}`, `Event ${index + 1}`, '2099-02-01T20:00:00Z'),
        event_type: index % 2 === 0 ? 'live_music' : 'theatre',
      }));
      const featuredIds = new Set(events.slice(0, 10).map((event) => event.poster_id));

      const [baselineEvents] = createSignal(events);
      const [searchActive] = createSignal(false);
      const [searchResults] = createSignal<EventSummary[]>([]);
      const [cityContextSlug] = createSignal<string | null>(null);
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('all');
      const [likedPosterIds] = createSignal(new Set<string>());
      const [featuredPosterIds] = createSignal(featuredIds);
      const [excludeFeaturedPosterIds] = createSignal(true);

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
        activeTab,
        likedPosterIds,
        featuredPosterIds,
        excludeFeaturedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.visibleEvents().length).toBe(25);
      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual(
        events.map((event) => event.poster_id)
      );

      dispose();
    });
  });

  it('keeps featured IDs for filtered tabs when dedupe would empty the list', () => {
    createRoot((dispose) => {
      const featuredMusicA = {
        ...buildLandingEvent('featured-music-1', 'Featured Music 1', '2099-02-01T20:00:00Z'),
        event_type: 'live_music',
        venue_city: 'Amsterdam',
      };
      const featuredMusicB = {
        ...buildLandingEvent('featured-music-2', 'Featured Music 2', '2099-02-02T20:00:00Z'),
        event_type: 'live_music',
        venue_city: 'Amsterdam',
      };
      const theatreEvent = {
        ...buildLandingEvent('theatre-1', 'Theatre Event', '2099-02-03T20:00:00Z'),
        event_type: 'theatre',
        venue_city: 'Amsterdam',
      };

      const [baselineEvents] = createSignal([featuredMusicA, featuredMusicB, theatreEvent]);
      const [searchActive] = createSignal(false);
      const [searchResults] = createSignal<EventSummary[]>([]);
      const [cityContextSlug] = createSignal<string | null>('amsterdam');
      const [searchCity] = createSignal<string | null>(null);
      const [activeTab] = createSignal<FilterTab>('live_music');
      const [likedPosterIds] = createSignal(new Set<string>());
      const [featuredPosterIds] = createSignal(
        new Set(['featured-music-1', 'featured-music-2'])
      );
      const [excludeFeaturedPosterIds] = createSignal(true);

      const filters = useLandingEventFilters({
        baselineEvents,
        searchActive,
        searchResults,
        cityContextSlug,
        searchCity,
        activeTab,
        likedPosterIds,
        featuredPosterIds,
        excludeFeaturedPosterIds,
        maxEventTypeTabs: 4,
      });

      expect(filters.visibleEvents().map((event) => event.poster_id)).toEqual([
        'featured-music-1',
        'featured-music-2',
      ]);

      dispose();
    });
  });
});
