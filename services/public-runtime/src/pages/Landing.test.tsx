import { screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary, EventsResponse } from '@/types/event';
import { buildLandingEvent, buildLandingEventsResponse, renderLandingView } from '@/test-utils/landing';
import Landing from './Landing';

const mockFetchEvents = vi.fn();
const mockSearchEvents = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => mockFetchEvents(args),
  searchEvents: (args: {
    query: string;
    limit: number;
    time_intent?: 'today' | 'weekend';
    city?: string;
    timezone?: string;
  }) =>
    mockSearchEvents(args),
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
}));

vi.mock('@/lib/api/likes', () => ({
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
  fetchLikeStatus: () => Promise.resolve({ liked: false, count: 0 }),
  toggleLike: () => Promise.resolve({ liked: true, count: 1 }),
}));

vi.mock('@/lib/telemetry', () => ({
  submitSearchTelemetry: vi.fn(),
  submitSearchResultClickedTelemetry: vi.fn(),
  submitFilterAppliedTelemetry: vi.fn(),
  submitEventViewTelemetry: vi.fn(),
  submitEventDwellTelemetry: vi.fn(),
}));

vi.mock('@/lib/cache/eventList', () => ({
  readEventListCache: () => null,
  writeEventListCache: vi.fn(),
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  prefetchEventDetailsBatch: vi.fn(),
  prefetchEventDetail: vi.fn(),
  fetchEventDetailCached: vi.fn().mockResolvedValue(null),
  getCachedEventDetail: vi.fn(() => null),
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
}));

vi.mock('./landing/useFeaturedDetails', () => ({
  useFeaturedDetails: () => ({
    featuredEvents: () => [],
    featuredDetails: () => null,
  }),
}));

vi.mock('@/hooks/useReadyDrafts', () => ({
  useReadyDrafts: () => ({
    drafts: () => [],
    draftsLoading: () => false,
    readyCount: () => 0,
    hasReadyDrafts: () => false,
    processingCount: () => 0,
    refetch: vi.fn(),
  }),
}));

vi.mock('@/components/FeaturedCarousel', () => ({
  default: () => <div data-testid="featured-carousel" />,
  FeaturedCarouselSkeleton: () => <div data-testid="featured-carousel-skeleton" />,
}));

vi.mock('@/components/UploadModal', () => ({
  default: () => <div data-testid="upload-modal" />,
}));

vi.mock('@/components/layout', () => ({
  Header: (props: { onLogoClick?: () => void }) => (
    <header>
      <button type="button" data-testid="header-logo" onClick={() => props.onLogoClick?.()}>
        localPulse
      </button>
    </header>
  ),
  Footer: () => <footer data-testid="footer" />,
}));

vi.mock('@/components/SearchModal', () => ({
  default: (props: {
    open: boolean;
    query: string;
    onInput: (value: string) => void;
    onSubmit: () => void;
  }) => (
    <div>
      <input
        aria-label="Search modal input"
        value={props.query}
        onInput={(event) => props.onInput(event.currentTarget.value)}
      />
      <button type="button" onClick={() => props.onSubmit()}>
        Submit search
      </button>
      <span data-open={props.open ? 'true' : 'false'} />
    </div>
  ),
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

vi.mock('./landing/LandingEventsSection', () => ({
  default: (props: {
    events: EventSummary[];
    onTabChange?: (tab: string) => void;
    search?: {
      onTimeIntentChange?: (intent: 'today' | 'weekend' | null) => void;
    };
  }) => (
    <section>
      <button
        type="button"
        data-testid="show-all-events"
        onClick={() => props.onTabChange?.('all')}
      >
        Show all events
      </button>
      <button
        type="button"
        data-testid="show-past-events"
        onClick={() => props.onTabChange?.('past')}
      >
        Show past events
      </button>
      <button
        type="button"
        data-testid="show-weekend-events"
        onClick={() => props.search?.onTimeIntentChange?.('weekend')}
      >
        Show weekend events
      </button>
      <ul>
        {props.events.map((event) => (
          <li>{event.title}</li>
        ))}
      </ul>
    </section>
  ),
}));

vi.mock('@/stores/auth', () => {
  const [user] = createSignal({ id: 'user-1', email: 'test@example.com' });
  const [profile] = createSignal(null);
  const [profileLoaded] = createSignal(true);
  const [loading] = createSignal(false);
  const [initialized] = createSignal(true);
  const [authEvent] = createSignal(null);
  const isAuthenticated = () => !!user();

  return {
    useAuth: () => ({ user, profile, profileLoaded, loading, initialized, authEvent, isAuthenticated }),
    getAccessToken: () => 'token-123',
  };
});

describe('Landing', () => {
  beforeEach(() => {
    mockFetchEvents.mockReset();
    mockSearchEvents.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
    history.replaceState({}, '', '/');
  });

  it('renders filters and results', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
      buildLandingEvent('2', 'Event Two'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    expect(await screen.findByText('Event One')).toBeInTheDocument();
    expect(screen.getByText('Event Two')).toBeInTheDocument();
  });

  it('does not keep the featured skeleton mounted after an empty featured load', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    expect(await screen.findByText('Event One')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByTestId('featured-carousel-skeleton')).not.toBeInTheDocument();
    });
  });

  it('applies filter and requests new data', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([buildLandingEvent('3', 'Art Show')]));

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    const heroInput = screen.getByLabelText('Search events');
    fireEvent.input(heroInput, { target: { value: 'art' } });

    const submitButton = screen.getByRole('button', { name: /explore/i });
    fireEvent.click(submitButton);

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalledWith(
        { query: 'art', limit: 30 }
      );
    });

    expect(await screen.findByText('Art Show')).toBeInTheDocument();
  });

  it('resets to the hero view when the header logo is clicked', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    mockSearchEvents.mockResolvedValue(buildLandingEventsResponse([buildLandingEvent('3', 'Art Show')]));

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    const heroInput = screen.getByLabelText('Search events');
    fireEvent.input(heroInput, { target: { value: 'art' } });

    fireEvent.click(screen.getByRole('button', { name: /explore/i }));

    expect(await screen.findByText('Art Show')).toBeInTheDocument();
    expect(screen.queryByText('Event One')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Search events')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('header-logo'));

    await waitFor(() => {
      expect(screen.getByLabelText('Search events')).toBeInTheDocument();
    });
    expect(screen.getByText('Event One')).toBeInTheDocument();
    expect(screen.queryByText('Art Show')).not.toBeInTheDocument();
  });

  it('drops lpEvent history state when logo clears city context on event routes', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);
    history.replaceState({ lpEvent: true, keepMe: 'yes' }, '', '/cities/amsterdam/');

    renderLandingView(() => <Landing />);

    await waitFor(() => {
      expect(mockFetchEvents).toHaveBeenCalled();
    });
    fireEvent.click(screen.getByTestId('header-logo'));

    await waitFor(() => {
      expect(window.location.pathname).toBe('/');
    });

    expect((history.state as { keepMe?: string } | null)?.keepMe).toBe('yes');
    expect((history.state as { lpEvent?: boolean } | null)?.lpEvent).toBeUndefined();

    history.replaceState({}, '', '/');
  });

  it('does not fall back to baseline events when search fails', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);
    mockSearchEvents.mockRejectedValue(new Error('search failed'));

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    const heroInput = screen.getByLabelText('Search events');
    fireEvent.input(heroInput, { target: { value: 'art' } });

    const submitButton = screen.getByRole('button', { name: /explore/i });
    fireEvent.click(submitButton);

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.queryByText('Event One')).not.toBeInTheDocument();
    });
  });

  it('restores query results when returning to All after weekend filter is applied', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);
    mockSearchEvents
      .mockResolvedValueOnce(
        buildLandingEventsResponse([
          buildLandingEvent('3', 'Amsterdam Weekend'),
          buildLandingEvent('4', 'Amsterdam Weekday'),
        ])
      )
      .mockResolvedValueOnce(buildLandingEventsResponse([buildLandingEvent('3', 'Amsterdam Weekend')]))
      .mockResolvedValueOnce(
        buildLandingEventsResponse([
          buildLandingEvent('3', 'Amsterdam Weekend'),
          buildLandingEvent('4', 'Amsterdam Weekday'),
        ])
      );

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    fireEvent.input(screen.getByLabelText('Search events'), { target: { value: 'amst' } });
    fireEvent.click(screen.getByRole('button', { name: /explore/i }));

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText('Amsterdam Weekday')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('show-weekend-events'));

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalledTimes(2);
    });
    expect(mockSearchEvents.mock.calls[1]?.[0]).toEqual(
      expect.objectContaining({ query: 'amst', time_intent: 'weekend' })
    );

    fireEvent.click(screen.getByTestId('show-all-events'));

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalledTimes(3);
    });

    const latestRequest = mockSearchEvents.mock.calls[2]?.[0] as
      | { query?: string; time_intent?: 'today' | 'weekend' }
      | undefined;
    expect(latestRequest?.query).toBe('amst');
    expect(latestRequest?.time_intent).toBeUndefined();
  });

  it('hides past events by default and shows them when Past Events is selected', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 0, 15));

    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Past Event', '2026-01-10'),
      buildLandingEvent('2', 'Upcoming Event', '2026-01-20'),
      buildLandingEvent('3', 'Undated Event', null),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    expect(await screen.findByText('Upcoming Event')).toBeInTheDocument();
    expect(screen.getByText('Undated Event')).toBeInTheDocument();
    expect(screen.queryByText('Past Event')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('show-past-events'));

    expect(await screen.findByText('Past Event')).toBeInTheDocument();
    expect(screen.queryByText('Upcoming Event')).not.toBeInTheDocument();
    expect(screen.queryByText('Undated Event')).not.toBeInTheDocument();
  });
});
