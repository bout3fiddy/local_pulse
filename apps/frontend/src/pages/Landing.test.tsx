import { render, screen, fireEvent, waitFor } from '@solidjs/testing-library';
import { createSignal } from 'solid-js';
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary, EventsResponse } from '@/types/event';
import Landing from './Landing';

const mockFetchEvents = vi.fn();
const mockSearchEvents = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => mockFetchEvents(args),
  searchEvents: (args: { query: string; limit: number }) =>
    mockSearchEvents(args),
  fetchLikeStatusBatch: () => Promise.resolve({ items: [] }),
}));

vi.mock('@/lib/telemetry', () => ({
  submitSearchTelemetry: vi.fn(),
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

vi.mock('@/components/FeaturedCarousel', () => ({
  default: () => <div data-testid="featured-carousel" />,
}));

vi.mock('@/components/UploadModal', () => ({
  default: () => <div data-testid="upload-modal" />,
}));

vi.mock('@/components/layout', () => ({
  Header: (props: {
    onSearch?: () => void;
    onSearchClear?: () => void;
  }) => (
    <header>
      <input
        aria-label="Search events"
        value=""
        onFocus={() => props.onSearch?.()}
      />
      <button type="button" onClick={() => props.onSearch?.()}>
        Open
      </button>
      <button type="button" onClick={() => props.onSearchClear?.()}>
        Clear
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

vi.mock('@/stores/auth', () => {
  const [user] = createSignal({ id: 'user-1', email: 'test@example.com' });
  const [profile] = createSignal(null);
  const [loading] = createSignal(false);
  const [initialized] = createSignal(true);
  const [authEvent] = createSignal(null);

  return {
    useAuth: () => ({ user, profile, loading, initialized, authEvent }),
    getAccessToken: () => 'token-123',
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
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

describe('Landing', () => {
  beforeEach(() => {
    mockFetchEvents.mockReset();
    mockSearchEvents.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders filters and results', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One'), buildEvent('2', 'Event Two')],
      count: 2,
      has_more: false,
    };
    mockFetchEvents.mockResolvedValue(response);

    render(() => <Landing />);

    expect(await screen.findByText('Event One')).toBeInTheDocument();
    expect(screen.getByText('Event Two')).toBeInTheDocument();
  });

  it('applies filter and requests new data', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    mockFetchEvents.mockResolvedValue(response);

    mockSearchEvents.mockResolvedValue({
      events: [buildEvent('3', 'Art Show')],
      count: 1,
      has_more: false,
    });

    render(() => <Landing />);

    await screen.findByText('Event One');

    const openButton = screen.getByText('Open');
    fireEvent.click(openButton);

    const modalInput = screen.getByLabelText('Search modal input');
    fireEvent.input(modalInput, { target: { value: 'art' } });

    const submitButton = screen.getByText('Submit search');
    fireEvent.click(submitButton);

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalledWith(
        { query: 'art', limit: 30 }
      );
    });

    expect(await screen.findByText('Art Show')).toBeInTheDocument();
  });

  it('does not fall back to baseline events when search fails', async () => {
    const response: EventsResponse = {
      events: [buildEvent('1', 'Event One')],
      count: 1,
      has_more: false,
    };
    mockFetchEvents.mockResolvedValue(response);
    mockSearchEvents.mockRejectedValue(new Error('search failed'));

    render(() => <Landing />);

    await screen.findByText('Event One');

    const openButton = screen.getByText('Open');
    fireEvent.click(openButton);

    const modalInput = screen.getByLabelText('Search modal input');
    fireEvent.input(modalInput, { target: { value: 'art' } });

    const submitButton = screen.getByText('Submit search');
    fireEvent.click(submitButton);

    await waitFor(() => {
      expect(mockSearchEvents).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.queryByText('Event One')).not.toBeInTheDocument();
    });
  });
});
