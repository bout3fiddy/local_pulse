import { fireEvent, render, screen, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import type { JSX } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary, EventsResponse } from '@/types/event';
import Layout from '@/components/layout/Layout';
import Landing from './Landing';
import { decrementModalCount, isModalOpen } from '@/stores/modal';

const fetchEventsMock = vi.fn();
const searchEventsMock = vi.fn();
const fetchDraftsMock = vi.fn();
const fetchDraftMediaMock = vi.fn();
const getDraftImageUrlMock = vi.fn();
const fetchUserPostersMock = vi.fn();
const deleteUserPosterMock = vi.fn();

let accessToken: string | null = 'token-123';

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => fetchEventsMock(args),
  searchEvents: (args: {
    query: string;
    limit: number;
    time_intent?: 'today' | 'weekend';
    city?: string;
    timezone?: string;
  }) => searchEventsMock(args),
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
  uploadIngestionMedia: vi.fn(),
}));

vi.mock('@/lib/api/likes', () => ({
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
  fetchLikeStatus: () => Promise.resolve({ liked: false, count: 0 }),
  toggleLike: () => Promise.resolve({ liked: true, count: 1 }),
}));

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
  fetchDraftMedia: (...args: unknown[]) => fetchDraftMediaMock(...args),
  getDraftImageUrl: (...args: unknown[]) => getDraftImageUrlMock(...args),
  createDraft: vi.fn().mockResolvedValue({ id: 'draft-1' }),
  updateDraft: vi.fn().mockResolvedValue({ id: 'draft-1' }),
  uploadDraftMedia: vi.fn(),
  syncDraftMedia: vi.fn(),
  deleteDraftMedia: vi.fn(),
  retryDraft: vi.fn(),
  deleteDraft: vi.fn(),
}));

vi.mock('@/lib/api/events', () => ({
  fetchUserPosters: () => fetchUserPostersMock(),
  deleteUserPoster: (...args: unknown[]) => deleteUserPosterMock(...args),
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  prefetchEventDetailsBatch: vi.fn(),
  prefetchEventDetail: vi.fn(),
  fetchEventDetailsBatchCached: vi.fn().mockResolvedValue({}),
  fetchEventDetailCached: vi.fn().mockResolvedValue(null),
  getCachedEventDetail: vi.fn(() => null),
}));

vi.mock('@/lib/cache/eventList', () => ({
  readEventListCache: () => null,
  writeEventListCache: vi.fn(),
}));

vi.mock('@/lib/prefetch/network', () => ({
  getNavigatorConnection: () => null,
  shouldPrefetch: () => false,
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
  consumeLikeIntent: () => null,
  setLikeIntent: vi.fn(),
  clearLikeIntent: vi.fn(),
}));

vi.mock('@/lib/telemetry', () => ({
  submitSearchTelemetry: vi.fn(),
  submitSearchResultClickedTelemetry: vi.fn(),
  submitFilterAppliedTelemetry: vi.fn(),
}));

vi.mock('./landing/useFeaturedDetails', () => ({
  useFeaturedDetails: () => ({
    featuredEvents: () => [],
    featuredDetails: () => null,
  }),
}));

vi.mock('./landing/LandingEventsSection', () => ({
  default: (props: { events: EventSummary[] }) => (
    <section>
      <ul>
        {props.events.map((event) => (
          <li>{event.title}</li>
        ))}
      </ul>
    </section>
  ),
}));

vi.mock('@/components/FeaturedCarousel', () => ({
  default: () => <div data-testid="featured-carousel" />,
}));

vi.mock('@/components/ConsentModal', () => ({
  default: () => <div data-testid="consent-modal" />,
}));

vi.mock('@/components/ConsentBanner', () => ({
  default: () => <div data-testid="consent-banner" />,
}));

vi.mock('@/components/OnboardingModal', () => ({
  default: () => <div data-testid="onboarding-modal" />,
}));

vi.mock('@/components/SearchModal', () => ({
  default: () => <div data-testid="search-modal" />,
}));

vi.mock('@/components/EventExpansion', () => ({
  default: () => <div data-testid="event-expansion" />,
}));

vi.mock('@/components/AuthPopover', () => ({
  default: (props: { trigger: JSX.Element }) => <div>{props.trigger}</div>,
}));

vi.mock('@/components/AuthModal', () => ({
  default: () => <div data-testid="auth-modal" />,
}));

vi.mock('@/components/ProfileMenu', () => ({
  default: () => <div data-testid="profile-menu" />,
}));

vi.mock('@/hooks/useMobile', () => ({
  useMobile: () => () => false,
}));

vi.mock('@solidjs/router', () => ({
  A: (props: { href: string; children: JSX.Element }) => (
    <a href={props.href}>{props.children}</a>
  ),
  useNavigate: () => vi.fn(),
}));

vi.mock('@/stores/auth', () => {
  const [user] = createSignal({ id: 'user-1', email: 'test@example.com' });
  const [profile] = createSignal({ display_name: 'User', cities: [] });
  const [profileLoaded] = createSignal(true);
  const [loading] = createSignal(false);
  const [initialized] = createSignal(true);
  const [authEvent] = createSignal(null);

  return {
    useAuth: () => ({
      user,
      profile,
      profileLoaded,
      loading,
      initialized,
      authEvent,
      isAuthenticated: () => true,
    }),
    getAccessToken: () => accessToken,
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

const renderLanding = () =>
  render(() => (
    <Layout>
      <Landing />
    </Layout>
  ));

describe('Landing refresh regression', () => {
  beforeEach(() => {
    fetchEventsMock.mockReset();
    searchEventsMock.mockReset();
    fetchDraftsMock.mockReset();
    fetchDraftMediaMock.mockReset();
    getDraftImageUrlMock.mockReset();
    fetchUserPostersMock.mockReset();
    deleteUserPosterMock.mockReset();
    accessToken = 'token-123';
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      statusText: 'OK',
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({}),
      text: async () => '',
    }) as typeof fetch;
    while (isModalOpen()) {
      decrementModalCount();
    }
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('does not render the global loading fallback when publish is clicked', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);
    fetchDraftsMock
      .mockResolvedValueOnce([])
      .mockReturnValueOnce(new Promise(() => {}));
    fetchUserPostersMock.mockResolvedValue([]);

    renderLanding();

    await screen.findByText('Event One');

    fireEvent.click(screen.getByRole('button', { name: /publish/i }));

    await screen.findByText('Publish Poster');
    expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
  });

  it('does not render the global loading fallback when the publish modal closes', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);
    fetchDraftsMock
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([])
      .mockReturnValueOnce(new Promise(() => {}));
    fetchUserPostersMock.mockResolvedValue([]);
    fetchDraftMediaMock.mockResolvedValue([]);
    getDraftImageUrlMock.mockResolvedValue(null);

    renderLanding();

    await screen.findByText('Event One');

    fireEvent.click(screen.getByRole('button', { name: /publish/i }));
    await screen.findByText('Publish Poster');

    fireEvent.click(screen.getByLabelText('Close'));

    await waitFor(() => {
      expect(fetchDraftsMock.mock.calls.length).toBeGreaterThanOrEqual(3);
    });

    await waitFor(() => {
      expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
    });
  });

  it('does not render the global loading fallback during draft polling', async () => {
    vi.useFakeTimers();
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    fetchEventsMock.mockResolvedValueOnce(response);
    fetchDraftsMock
      .mockResolvedValueOnce([])
      .mockReturnValueOnce(new Promise(() => {}));
    fetchUserPostersMock.mockResolvedValue([]);

    renderLanding();

    await screen.findByText('Event One');

    await vi.advanceTimersByTimeAsync(30000);

    expect(fetchDraftsMock.mock.calls.length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
  });
});
