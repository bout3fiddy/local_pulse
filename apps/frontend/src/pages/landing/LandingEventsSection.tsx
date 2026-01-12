import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import { PosterCarousel } from '@/components/PosterCarousel';
import SearchResultsHeader from '@/components/SearchResultsHeader';
import EventFilterTabs, { type FilterTab, type EventTypeTab } from '@/components/EventFilterTabs';
import { useMobile } from '@/hooks/useMobile';
import type { EventSummary } from '@/types/event';

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  baselineErrorMessage: string | null;
  searchErrorMessage: string | null;
  showEmptyState: boolean;
  searchActive: boolean;
  searchView: boolean;
  searchLoading: boolean;
  searchAnimating: boolean;
  searchQuery?: string;
  searchCount?: number;
  onClearSearch?: () => void;
  emptyMessage?: string;
  skeletonCount: number;
  onEventClick: (event: EventSummary) => void;
  onEventHover?: (event: EventSummary) => void;
  onRetry: () => void;
  isAuthenticated?: boolean;
  activeTab?: FilterTab;
  onTabChange?: (tab: FilterTab) => void;
  eventTypeTabs?: EventTypeTab[];
}

const SearchMessage: Component<{ message: string }> = (props) => (
  <div class="search-message">
    <p>{props.message}</p>
  </div>
);

/**
 * Renders either PosterCarousel (mobile) or PosterGrid (desktop).
 */
function EventsDisplay(props: {
  events: EventSummary[];
  loading: boolean;
  skeletonCount: number;
  onEventClick: (event: EventSummary) => void;
  onEventHover?: (event: EventSummary) => void;
}) {
  const isMobile = useMobile();

  return (
    <Show
      when={isMobile()}
      fallback={
        <PosterGrid
          events={props.events}
          loading={props.loading}
          skeletonCount={props.skeletonCount}
          onEventClick={props.onEventClick}
          onEventHover={props.onEventHover}
        />
      }
    >
      <PosterCarousel
        events={props.events}
        loading={props.loading}
        skeletonCount={Math.min(props.skeletonCount, 4)}
        onEventClick={props.onEventClick}
        onEventHover={props.onEventHover}
      />
    </Show>
  );
}

const LandingEventsSection: Component<LandingEventsSectionProps> = (props) => (
  <section id="events" class="landing-events">
    <div
      class={`landing-events-inner ${props.searchView ? 'landing-events-inner--search' : ''}`}
    >
      <Show when={!props.searchView}>
        <header class="events-section-header">
          <h2 class="events-section-title">Browse Events</h2>
          <p class="events-section-subtitle">Pick a vibe and discover what's happening near you</p>
          <Show when={props.activeTab && props.onTabChange}>
            <EventFilterTabs
              activeTab={props.activeTab!}
              onTabChange={props.onTabChange!}
              eventTypeTabs={props.eventTypeTabs}
              showLikesTab={props.isAuthenticated}
            />
          </Show>
        </header>
      </Show>
      <Show when={props.searchActive && props.searchQuery}>
        <SearchResultsHeader
          query={props.searchQuery ?? ''}
          count={props.searchCount ?? 0}
          onClear={props.onClearSearch}
        />
      </Show>
      <Show when={props.searchActive && props.searchErrorMessage}>
        <SearchMessage message={props.searchErrorMessage ?? 'Search failed.'} />
      </Show>
      <Show
        when={!props.searchActive && props.baselineErrorMessage}
        fallback={(
          <Show
            when={!props.showEmptyState}
            fallback={props.searchActive && props.emptyMessage ? <SearchMessage message={props.emptyMessage} /> : <EmptyState message={props.emptyMessage} />}
          >
            <div class={`search-grid-shell ${props.searchAnimating ? 'search-grid-shell--animate' : ''}`}>
              <EventsDisplay
                events={props.events}
                loading={props.gridLoading}
                skeletonCount={props.skeletonCount}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
              />
              <Show when={props.searchActive && props.searchLoading}>
                <div class="search-grid-overlay" aria-hidden="true">
                  <span class="search-grid-overlay-bar" />
                </div>
              </Show>
            </div>
          </Show>
        )}
      >
        <ErrorState
          error={props.baselineErrorMessage ?? 'Failed to load events'}
          onRetry={props.onRetry}
        />
      </Show>
    </div>
  </section>
);

export default LandingEventsSection;
