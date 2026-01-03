import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import SearchResultsHeader from '@/components/SearchResultsHeader';
import type { EventSummary } from '@/types/event';

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  gridErrorMessage: string | null;
  showEmptyState: boolean;
  searchActive: boolean;
  searchQuery?: string;
  searchCount?: number;
  onClearSearch?: () => void;
  emptyMessage?: string;
  skeletonCount: number;
  onEventClick: (event: EventSummary) => void;
  onRetry: () => void;
}

const SearchMessage: Component<{ message: string }> = (props) => (
  <div class="search-message">
    <p>{props.message}</p>
  </div>
);

const LandingEventsSection: Component<LandingEventsSectionProps> = (props) => (
  <section id="events" class="landing-events">
    <div
      class={`landing-events-inner ${props.searchActive ? 'landing-events-inner--search' : ''}`}
    >
      <Show when={!props.searchActive}>
        <header class="events-section-header">
          <h2 class="events-section-title">Browse Events</h2>
          <p class="events-section-subtitle">Explore these fun upcoming events happenings</p>
        </header>
      </Show>
      <Show when={props.searchActive && props.searchQuery}>
        <SearchResultsHeader
          query={props.searchQuery ?? ''}
          count={props.searchCount ?? 0}
          onClear={props.onClearSearch}
        />
      </Show>
      <Show
        when={!props.gridErrorMessage}
        fallback={(
          props.searchActive
            ? <SearchMessage message={props.gridErrorMessage ?? 'Search failed.'} />
            : (
              <ErrorState
                error={props.gridErrorMessage ?? 'Failed to load events'}
                onRetry={props.onRetry}
              />
            )
        )}
      >
        <Show
          when={!props.showEmptyState}
          fallback={props.searchActive && props.emptyMessage ? <SearchMessage message={props.emptyMessage} /> : <EmptyState message={props.emptyMessage} />}
        >
          <PosterGrid
            events={props.events}
            loading={props.gridLoading}
            skeletonCount={props.skeletonCount}
            onEventClick={props.onEventClick}
          />
        </Show>
      </Show>
    </div>
  </section>
);

export default LandingEventsSection;
