import { render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@localpulse/api-contracts';
import LandingEventsSection from './LandingEventsSection';

vi.mock('@/lib/api/likes', () => ({
  fetchLikeStatus: vi.fn().mockResolvedValue({ liked: false, count: 0 }),
  toggleLike: vi.fn().mockResolvedValue({ liked: true, count: 1 }),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => ({
    isAuthenticated: () => false,
    user: () => null,
  }),
  getAccessToken: () => null,
  isAuthBypassed: () => false,
}));

const buildEvent = (posterId: string): EventSummary => ({
  poster_id: posterId,
  title: `Event ${posterId}`,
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
  poster_url: `/api/posters/${posterId}.jpg`,
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,  embed_urls: [],
  ticketing_url: null,

  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

const baseProps = {
  events: [buildEvent('1')],
  gridLoading: false,
  baselineErrorMessage: null,
  showEmptyState: false,
  search: {
    active: false,
    view: false,
    loading: false,
    animating: false,
    query: '',
    errorMessage: null,
    emptyMessage: undefined,
    onClear: () => undefined,
  },
  skeletonCount: 4,
  onEventClick: () => undefined,
  onRetry: () => undefined,
};

describe('LandingEventsSection', () => {
  it('renders the poster grid for browse view', () => {
    const { container } = render(() => <LandingEventsSection {...baseProps} />);
    expect(container.querySelector('.poster-masonry')).toBeTruthy();
  });

  it('keeps the grid visible when a search error occurs', () => {
    const { container } = render(() => (
      <LandingEventsSection
        {...baseProps}
        search={{
          ...baseProps.search,
          active: true,
          view: true,
          errorMessage: 'Search failed',
        }}
      />
    ));

    expect(screen.getByText('Search failed')).toBeInTheDocument();
    expect(container.querySelector('.poster-masonry')).toBeTruthy();
  });

  it('shows baseline error state only when not searching', () => {
    render(() => (
      <LandingEventsSection
        {...baseProps}
        baselineErrorMessage="Failed to load events"
      />
    ));

    expect(
      screen.getByRole('heading', { name: 'Failed to load events' }),
    ).toBeInTheDocument();
  });

  it('renders a loading overlay during search requests', () => {
    const { container } = render(() => (
      <LandingEventsSection
        {...baseProps}
        search={{
          ...baseProps.search,
          active: true,
          view: true,
          loading: true,
        }}
      />
    ));

    expect(container.querySelector('.search-grid-overlay')).toBeTruthy();
  });

  it('does not flash the poster grid when re-searching from an empty state', () => {
    const { container } = render(() => (
      <LandingEventsSection
        {...baseProps}
        events={[]}
        showEmptyState
        search={{
          ...baseProps.search,
          active: true,
          view: true,
          loading: true,
          emptyMessage: 'Nothing here',
        }}
      />
    ));

    expect(screen.getByText('Nothing here')).toBeInTheDocument();
    expect(container.querySelector('.poster-masonry')).toBeNull();
    expect(container.querySelector('.search-grid-overlay-bar')).toBeTruthy();
  });

  it('shows empty state messaging when results are empty', () => {
    render(() => (
      <LandingEventsSection
        {...baseProps}
        showEmptyState
        search={{
          ...baseProps.search,
          active: true,
          view: true,
          emptyMessage: 'Nothing here',
        }}
      />
    ));

    expect(screen.getByText('Nothing here')).toBeInTheDocument();
  });
});
