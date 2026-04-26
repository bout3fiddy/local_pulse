import { screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary, EventsResponse } from '@localpulse/api-contracts';
import { buildLandingEvent, buildLandingEventsResponse, renderLandingView } from '@/test-utils/landing';
import Landing from './Landing';

const mockFetchEvents = vi.fn();
const mockFetchPastEvents = vi.fn();
const mockSearchEvents = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => mockFetchEvents(args),
  fetchPastEvents: (args: { limit?: number; city?: string }) =>
    mockFetchPastEvents(args),
  fetchCityCounts: () => Promise.resolve({ cities: [] }),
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

vi.mock('@/components/UploadModal', () => ({
  default: () => <div data-testid="upload-modal" />,
}));

vi.mock('@/components/CalendarModal', () => ({
  default: (props: { open: boolean; event: EventSummary; onOpenChange?: (open: boolean) => void }) => (
    <div data-testid="calendar-modal" data-open={props.open ? 'true' : 'false'}>
      <span>{props.event.title}</span>
      <button type="button" onClick={() => props.onOpenChange?.(false)}>
        Close calendar
      </button>
    </div>
  ),
}));

vi.mock('@/components/layout', () => ({
  Header: (props: { onLogoClick?: () => void }) => (
    <header>
      <button type="button" data-testid="header-logo" onClick={() => props.onLogoClick?.()}>
        localPulse
      </button>
    </header>
  ),
  Footer: (props: { paginating?: boolean; sticky?: boolean }) => (
    <footer
      data-testid="footer"
      data-paginating={props.paginating ? 'true' : 'false'}
      data-sticky={props.sticky ? 'true' : 'false'}
    />
  ),
}));

vi.mock('@/components/OnboardingModal', () => ({
  default: () => <div data-testid="onboarding-modal" />,
}));

vi.mock('./LandingEventsSection', () => ({
  default: (props: {
    events: EventSummary[];
    gridLoading?: boolean;
    baselineErrorMessage?: string | null;
    showEmptyState?: boolean;
    onCalendarClick?: (event: EventSummary) => void;
    onInfiniteScrollChange?: (enabled: boolean) => void;
  }) => (
    <section
      data-testid="landing-events-section"
      data-grid-loading={props.gridLoading ? 'true' : 'false'}
      data-baseline-error={props.baselineErrorMessage ?? ''}
      data-empty-state={props.showEmptyState ? 'true' : 'false'}
    >
      <button
        type="button"
        data-testid="open-calendar-modal"
        onClick={() => props.events[0] && props.onCalendarClick?.(props.events[0])}
      >
        Open calendar modal
      </button>
      <button
        type="button"
        data-testid="enable-infinite-scroll"
        onClick={() => props.onInfiniteScrollChange?.(true)}
      >
        Enable infinite scroll
      </button>
      <button
        type="button"
        data-testid="disable-infinite-scroll"
        onClick={() => props.onInfiniteScrollChange?.(false)}
      >
        Disable infinite scroll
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
    isAuthBypassed: () => false,
  };
});

describe('Landing', () => {
  beforeEach(() => {
    mockFetchEvents.mockReset();
    mockFetchPastEvents.mockReset();
    mockSearchEvents.mockReset();
    mockFetchPastEvents.mockResolvedValue(buildLandingEventsResponse([]));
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

  it('clears search results when the header logo is clicked', async () => {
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

    // Hero search input stays visible (inline search)
    expect(screen.getByLabelText('Search events')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('header-logo'));

    await waitFor(() => {
      expect(screen.getByText('Event One')).toBeInTheDocument();
    });
    expect(screen.queryByText('Art Show')).not.toBeInTheDocument();
  });

  it('keeps CalendarModal mounted while closing so the exit transition can play', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);
    await screen.findByText('Event One');

    fireEvent.click(screen.getByTestId('open-calendar-modal'));

    const modal = await screen.findByTestId('calendar-modal');
    expect(modal.getAttribute('data-open')).toBe('true');

    fireEvent.click(screen.getByRole('button', { name: /close calendar/i }));

    expect(screen.getByTestId('calendar-modal').getAttribute('data-open')).toBe('false');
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

  it('filters events client-side when weekend tab is selected', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 2, 20)); // Friday 2026-03-20

    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Saturday Gig', '2026-03-21'),   // Saturday
      buildLandingEvent('2', 'Monday Meeting', '2026-03-23'), // Monday
      buildLandingEvent('3', 'Sunday Brunch', '2026-03-22'),  // Sunday
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    expect(await screen.findByText('Saturday Gig')).toBeInTheDocument();
    expect(screen.getByText('Monday Meeting')).toBeInTheDocument();
    expect(screen.getByText('Sunday Brunch')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: /weekends/i }));

    await waitFor(() => {
      expect(screen.getByText('Saturday Gig')).toBeInTheDocument();
      expect(screen.getByText('Sunday Brunch')).toBeInTheDocument();
      expect(screen.queryByText('Monday Meeting')).not.toBeInTheDocument();
    });

    // No search API call — filtering is client-side
    expect(mockSearchEvents).not.toHaveBeenCalled();

    // Switching back to All restores all events
    fireEvent.click(screen.getByRole('tab', { name: /^all$/i }));

    await waitFor(() => {
      expect(screen.getByText('Monday Meeting')).toBeInTheDocument();
      expect(screen.getByText('Saturday Gig')).toBeInTheDocument();
    });
  });

  it('hides past events by default and shows them when Past Events is selected', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 0, 15));

    // Backend now excludes past from /api/events; the Past tab is
    // backed by a dedicated /api/events/past endpoint loaded on demand.
    const upcomingResponse: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('2', 'Upcoming Event', '2026-01-20'),
      buildLandingEvent('3', 'Undated Event', null),
    ]);
    const pastResponse: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Past Event', '2026-01-10'),
    ]);
    mockFetchEvents.mockResolvedValue(upcomingResponse);
    mockFetchPastEvents.mockResolvedValue(pastResponse);

    renderLandingView(() => <Landing />);

    expect(await screen.findByText('Upcoming Event')).toBeInTheDocument();
    expect(screen.getByText('Undated Event')).toBeInTheDocument();
    expect(screen.queryByText('Past Event')).not.toBeInTheDocument();
    // Past resource must NOT fire until the user selects the tab.
    expect(mockFetchPastEvents).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('tab', { name: /past events/i }));

    expect(await screen.findByText('Past Event')).toBeInTheDocument();
    expect(screen.queryByText('Upcoming Event')).not.toBeInTheDocument();
    expect(screen.queryByText('Undated Event')).not.toBeInTheDocument();
    expect(mockFetchPastEvents).toHaveBeenCalled();
  });

  // Regression for PR #139 follow-up (Codex P2): the Past tab is backed
  // by a separate /api/events/past resource, so its loading + error
  // state must drive `gridLoading` and `baselineErrorMessage` while the
  // tab is active. Previously these were sourced exclusively from the
  // upcoming feed, so a slow Past fetch rendered as "no events" and a
  // failed Past fetch surfaced as empty rather than as an error.
  it('reports gridLoading while /api/events/past is in flight on the Past tab', async () => {
    const upcomingResponse: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('2', 'Upcoming Event', '2030-01-20'),
    ]);
    mockFetchEvents.mockResolvedValue(upcomingResponse);
    let resolvePast: ((value: EventsResponse) => void) | undefined;
    mockFetchPastEvents.mockImplementation(
      () =>
        new Promise<EventsResponse>((resolve) => {
          resolvePast = resolve;
        }),
    );

    renderLandingView(() => <Landing />);
    expect(await screen.findByText('Upcoming Event')).toBeInTheDocument();
    await waitFor(() => {
      expect(
        screen.getByTestId('landing-events-section').getAttribute('data-grid-loading'),
      ).toBe('false');
    });

    fireEvent.click(screen.getByRole('tab', { name: /past events/i }));

    await waitFor(() => {
      expect(
        screen.getByTestId('landing-events-section').getAttribute('data-grid-loading'),
      ).toBe('true');
    });
    // Empty-state must stay suppressed while the fetch is in flight.
    expect(
      screen.getByTestId('landing-events-section').getAttribute('data-empty-state'),
    ).toBe('false');

    resolvePast?.(buildLandingEventsResponse([buildLandingEvent('1', 'Past Event', '2020-01-10')]));
    await waitFor(() => {
      expect(
        screen.getByTestId('landing-events-section').getAttribute('data-grid-loading'),
      ).toBe('false');
    });
  });

  it('marks the footer sticky after infinite scroll is enabled', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    const footer = screen.getByTestId('footer');
    expect(footer.getAttribute('data-sticky')).toBe('false');

    fireEvent.click(screen.getByTestId('enable-infinite-scroll'));

    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });
  });

  it('unsticks the footer when the user scrolls up', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    fireEvent.click(screen.getByTestId('enable-infinite-scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    // Simulate scrolling down then back up.
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 500 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    Object.defineProperty(window, 'scrollY', { configurable: true, value: 300 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('false');
    });

    // Scrolling back down re-sticks while infinite scroll is still enabled.
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 500 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });
  });

  it('force-sticks the footer near the bottom of the page', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    fireEvent.click(screen.getByTestId('enable-infinite-scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    // Fake a tall document so (scrollHeight - innerHeight) is known.
    Object.defineProperty(document.documentElement, 'scrollHeight', { configurable: true, value: 2000 });
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: 800 });
    // maxScroll = 1200. Park within BOTTOM_THRESHOLD (120) of the end.
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 1150 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    // Overscroll rebound: scrollY briefly ticks down by 20px — still within
    // bottom threshold, footer must remain stuck (not slide away).
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 1130 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });
  });

  it('force-unsticks the footer near the top of the page', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    fireEvent.click(screen.getByTestId('enable-infinite-scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    // User scrolls back toward the top — even a tiny positive delta (rubber-band
    // jitter) must NOT re-emerge the footer below the top threshold.
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 50 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('false');
    });

    // Simulated jitter: scrollY ticks up by 2px (below delta threshold, inside
    // top threshold) — still should not stick.
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 52 });
    window.dispatchEvent(new Event('scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('false');
    });
  });

  it('resets footer sticky when pagination mode disables', async () => {
    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Event One'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Event One');

    fireEvent.click(screen.getByTestId('enable-infinite-scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('true');
    });

    fireEvent.click(screen.getByTestId('disable-infinite-scroll'));
    await waitFor(() => {
      expect(screen.getByTestId('footer').getAttribute('data-sticky')).toBe('false');
    });
  });

  it('scrubs ?tab= from the URL when the requested tab is not a known event_type', async () => {
    history.replaceState({}, '', '/?tab=nonsensefoo');

    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Some Event', null, 'music'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Some Event');

    await waitFor(() => {
      const params = new URLSearchParams(window.location.search);
      expect(params.get('tab')).toBeNull();
    });
  });

  it('restores ?tab= from the URL when the requested tab matches a known event_type', async () => {
    history.replaceState({}, '', '/?tab=storytelling');

    const response: EventsResponse = buildLandingEventsResponse([
      buildLandingEvent('1', 'Grief Workshop', null, 'storytelling'),
      buildLandingEvent('2', 'Music Show', null, 'music'),
    ]);
    mockFetchEvents.mockResolvedValue(response);

    renderLandingView(() => <Landing />);

    await screen.findByText('Grief Workshop');

    await waitFor(() => {
      const storytellingTab = screen.getByRole('tab', { name: /storytelling/i });
      expect(storytellingTab.getAttribute('aria-selected')).toBe('true');
    });
  });
});
