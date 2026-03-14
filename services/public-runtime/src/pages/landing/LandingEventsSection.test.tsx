import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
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
    inputValue: '',
    submitDisabled: false,
    count: 0,
    errorMessage: null,
    emptyMessage: undefined,
    onInput: () => undefined,
    onSubmit: () => undefined,
    onClear: () => undefined,
    timeIntent: null,
    onTimeIntentChange: () => undefined,
    city: null,
    cityOptions: [],
    onCityChange: () => undefined,
  },
  skeletonCount: 4,
  onEventClick: () => undefined,
  onRetry: () => undefined,
};

describe('LandingEventsSection', () => {
  it('renders filter tabs directly when search view is inactive', () => {
    render(() => (
      <LandingEventsSection
        {...baseProps}
        activeTab="all"
        onTabChange={() => undefined}
      />
    ));

    expect(screen.getByRole('tablist')).toBeInTheDocument();
  });

  it('hides browse header when search view is active', () => {
    render(() => (
      <LandingEventsSection
        {...baseProps}
        search={{ ...baseProps.search, view: true }}
      />
    ));

    expect(screen.queryByText('Browse Events')).toBeNull();
  });

  it('renders filter tabs when city context is set', () => {
    render(() => (
      <LandingEventsSection
        {...baseProps}
        cityContextLabel="Amsterdam"
        activeTab="all"
        onTabChange={() => undefined}
      />
    ));

    expect(screen.getByRole('tablist')).toBeInTheDocument();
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
      screen.getByRole('heading', { name: 'Failed to load events' })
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

  describe('EventFilterTabs', () => {
    it('renders tabs without My Likes when isAuthenticated is false', () => {
      render(() => (
        <LandingEventsSection
          {...baseProps}
          isAuthenticated={false}
          activeTab="all"
          onTabChange={() => undefined}
        />
      ));

      expect(screen.getByRole('tablist')).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
      expect(screen.queryByRole('tab', { name: /my likes/i })).toBeNull();
    });

    it('renders tabs with My Likes when isAuthenticated is true', () => {
      render(() => (
        <LandingEventsSection
          {...baseProps}
          isAuthenticated
          activeTab="all"
          onTabChange={() => undefined}
        />
      ));

      expect(screen.getByRole('tablist')).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /my likes/i })).toBeInTheDocument();
    });

    it('renders tabs during search results when search is active', () => {
      render(() => (
        <LandingEventsSection
          {...baseProps}
          search={{ ...baseProps.search, active: true, view: true }}
          isAuthenticated
          activeTab="all"
          onTabChange={() => undefined}
        />
      ));

      expect(screen.getByRole('tablist')).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /past events/i })).toBeInTheDocument();
    });

    it('calls onTabChange when clicking a tab', () => {
      const onTabChange = vi.fn();
      render(() => (
        <LandingEventsSection
          {...baseProps}
          isAuthenticated
          activeTab="all"
          onTabChange={onTabChange}
        />
      ));

      const likesTab = screen.getByRole('tab', { name: /my likes/i });
      fireEvent.click(likesTab);

      expect(onTabChange).toHaveBeenCalledWith('likes');
    });

    it('does not render tabs when tab props are not provided', () => {
      render(() => <LandingEventsSection {...baseProps} isAuthenticated />);

      expect(screen.queryByRole('tablist')).toBeNull();
    });

    it('renders event type tabs when provided', () => {
      render(() => (
        <LandingEventsSection
          {...baseProps}
          activeTab="all"
          onTabChange={() => undefined}
          eventTypeTabs={[
            { type: 'dj_set', label: 'DJ Set' },
            { type: 'concert', label: 'Concert' },
          ]}
        />
      ));

      expect(screen.getByRole('tab', { name: 'DJ Set' })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'Concert' })).toBeInTheDocument();
    });

    it('renders both My Likes and event type tabs when authenticated', () => {
      render(() => (
        <LandingEventsSection
          {...baseProps}
          isAuthenticated
          activeTab="all"
          onTabChange={() => undefined}
          eventTypeTabs={[{ type: 'dj_set', label: 'DJ Set' }]}
        />
      ));

      expect(screen.getByRole('tab', { name: /all/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: /my likes/i })).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'DJ Set' })).toBeInTheDocument();
    });
  });
});
