import { render, screen, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary, EventsResponse } from '@/types/event';
import Landing from './Landing';

const fetchEventsMock = vi.fn();
const prefetchEventDetailsBatchMock = vi.fn();
const useReadyDraftsMock = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => fetchEventsMock(args),
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
}));

vi.mock('@/lib/api/likes', () => ({
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
  fetchLikeStatus: () => Promise.resolve({ liked: false, count: 0 }),
  toggleLike: () => Promise.resolve({ liked: true, count: 1 }),
}));

vi.mock('@/lib/consent', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/consent')>();
  return {
    ...actual,
    buildConsentPreferences: (analytics: string) => ({ analytics }),
    loadConsentPreferences: vi.fn().mockResolvedValue(null),
    writeConsentPreferences: vi.fn().mockResolvedValue(null),
    clearAnonId: vi.fn(),
  };
});

vi.mock('@/lib/cache/eventDetails', () => {
  const mockEventDetail = {
    poster: { poster_id: '1', compiled_pulse_script: '# Test Event' },
    event: { poster_id: '1', title: 'Event One', event_datetime: null },
    performers: [],
    venue: null,
    poster_url: '/api/posters/1.jpg',
    poster_media: [],
  };
  return {
    prefetchEventDetailsBatch: (...args: unknown[]) => prefetchEventDetailsBatchMock(...args),
    prefetchEventDetail: vi.fn(),
    fetchEventDetailCached: vi.fn().mockResolvedValue(mockEventDetail),
    getCachedEventDetail: vi.fn(() => mockEventDetail),
  };
});

vi.mock('@/lib/cache/eventList', () => ({
  readEventListCache: () => null,
  writeEventListCache: vi.fn(),
}));

vi.mock('@/lib/prefetch/network', () => ({
  getNavigatorConnection: () => ({ effectiveType: '4g' }),
  shouldPrefetch: () => true,
}));

vi.mock('@/utils/posterEvents', () => ({
  onPosterPublished: () => () => undefined,
  onPosterDeleted: () => () => undefined,
  onPosterLiked: () => () => undefined,
  onPosterUnliked: () => () => undefined,
}));

vi.mock('@/utils/authIntent', () => ({
  consumeAuthIntent: () => null,
  setAuthIntent: vi.fn(),
  clearAuthIntent: vi.fn(),
}));

vi.mock('@/hooks/useReadyDrafts', () => ({
  useReadyDrafts: (...args: unknown[]) => useReadyDraftsMock(...args),
}));

vi.mock('@/utils/event', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/utils/event')>();
  return {
    ...actual,
    createEventSlug: (event: EventSummary) => `slug-${event.poster_id}`,
    getUrlEventSlug: () => 'slug-1',
    canonicalizeEventSlugFromQueryParam: () => null,
    findEventBySlug: (_events: EventSummary[], slug: string) =>
      slug === 'slug-1' ? _events[0] : null,
    getDisplayLocation: () => '',
    openEventHash: vi.fn(),
    closeEventHash: vi.fn(),
    getPosterIdFromSlug: (slug: string) => slug,
    createEventSummaryFromDetail: (detail: unknown) => detail,
  };
});

vi.mock('./landing/useFeaturedDetails', () => ({
  useFeaturedDetails: () => ({
    featuredEvents: () => [],
    featuredDetails: () => null,
  }),
}));

vi.mock('./landing/useLandingSearch', () => ({
  useLandingSearch: () => ({
    searchActive: () => false,
    searchResults: () => [],
    searchLoading: () => false,
    searchAnimating: () => false,
    searchError: () => null,
    searchQuery: () => '',
    searchSubmittedQuery: () => '',
    searchReady: () => false,
    searchFocus: () => false,
    searchTimeIntent: () => null,
    searchCity: () => null,
    searchCityOptions: () => [],
    setSearchFocus: vi.fn(),
    handleSearchClose: vi.fn(),
    handleSearchOpen: vi.fn(),
    handleSearchInput: vi.fn(),
    handleSearchTimeIntentChange: vi.fn(),
    handleSearchCityChange: vi.fn(),
    handleSearchSubmit: vi.fn(),
    handleSearchClear: vi.fn(),
    handleSearchRetry: vi.fn(),
  }),
}));

vi.mock('@/components/layout', () => ({
  Header: () => <header />,
  Footer: () => <footer />,
}));

vi.mock('@/components/FeaturedCarousel', () => ({
  default: () => <div data-testid="featured-carousel" />,
}));

vi.mock('@/components/ConsentModal', () => ({
  default: (props: { open: boolean }) => (
    <div data-testid="consent-modal" data-open={props.open} />
  ),
}));

vi.mock('@/components/ConsentBanner', () => ({
  default: (props: { open: boolean }) => (
    <div data-testid="consent-banner" data-open={props.open} />
  ),
}));

vi.mock('@/components/OnboardingModal', () => ({
  default: () => <div data-testid="onboarding-modal" />,
}));

vi.mock('@/components/SearchModal', () => ({
  default: () => <div data-testid="search-modal" />,
}));

vi.mock('@/components/EventExpansion', () => ({
  default: () => <button type="button" aria-label="Close">Close</button>,
}));

vi.mock('@/components/UploadModal', () => ({
  default: () => <div data-testid="upload-modal" />,
}));

vi.mock('@/components/LikeButton', () => ({
  default: () => <div data-testid="like-button" />,
}));

vi.mock('./landing/LandingEventsSection', () => ({
  default: () => <section data-testid="events-section" />,
}));

vi.mock('@/stores/auth', () => {
  const [user] = createSignal({ id: 'user-1', email: 'user@example.com' });
  const [profile] = createSignal({ display_name: 'User', cities: ['Amsterdam'] });
  const [profileLoaded] = createSignal(true);
  const [initialized] = createSignal(true);
  const [isAuthenticated] = createSignal(false);
  const [authEvent] = createSignal(null);

  return {
    useAuth: () => ({
      user,
      profile,
      profileLoaded,
      initialized,
      isAuthenticated,
      authEvent,
    }),
    getAccessToken: () => null,
  };
});

const buildEvent = (posterId: string, title: string): EventSummary => ({
  poster_id: posterId,
  title,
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

describe('Landing behavior', () => {
  beforeEach(() => {
    fetchEventsMock.mockReset();
    prefetchEventDetailsBatchMock.mockReset();
    useReadyDraftsMock.mockReset();
    if ('requestIdleCallback' in window) {
      delete (window as { requestIdleCallback?: unknown }).requestIdleCallback;
    }
    (window as { requestIdleCallback?: (cb: () => void) => void }).requestIdleCallback = (cb) => cb();
  });

  it('shows consent banner when no stored preferences', async () => {
    const response: EventsResponse = { events: [], count: 0, has_more: false };
    fetchEventsMock.mockResolvedValueOnce(response);

    render(() => <Landing />);

    const consentBanner = await screen.findByTestId('consent-banner');
    expect(consentBanner.getAttribute('data-open')).toBe('true');
  });

  it('opens event expansion when hash matches an event', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);

    render(() => <Landing />);

    const closeButton = await screen.findByRole('button', { name: /close/i });
    expect(closeButton).toBeInTheDocument();
  });

  it('prefetches event details when network allows', async () => {
    const response: EventsResponse = {
      events: [
        buildEvent('1', 'Event One'),
        buildEvent('2', 'Event Two'),
        buildEvent('3', 'Event Three'),
      ],
      count: 3,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);

    render(() => <Landing />);

    await waitFor(() => {
      expect(prefetchEventDetailsBatchMock).toHaveBeenCalledWith(['1', '2', '3']);
    });
  });

  it('renders events without relying on ready draft polling', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);

    render(() => <Landing />);

    await waitFor(() => {
      expect(fetchEventsMock).toHaveBeenCalled();
    });

    expect(useReadyDraftsMock).toHaveBeenCalled();
  });
});
