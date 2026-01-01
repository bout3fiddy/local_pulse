import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import type { EventSummary } from '@/types/event';

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  gridErrorMessage: string | null;
  showEmptyState: boolean;
  showSearchPlaceholder: boolean;
  searchMode: boolean;
  emptyMessage?: string;
  skeletonCount: number;
  onEventClick: (event: EventSummary) => void;
  onRetry: () => void;
}

const LandingEventsSection: Component<LandingEventsSectionProps> = (props) => (
  <section id="events" class="landing-events">
    <div
      class={`landing-events-inner ${props.searchMode ? 'landing-events-inner--search landing-search-results' : ''}`}
    >
      <Show
        when={!props.gridErrorMessage}
        fallback={(
          <ErrorState
            error={props.gridErrorMessage ?? 'Failed to load events'}
            onRetry={props.onRetry}
          />
        )}
      >
        <Show when={!props.showSearchPlaceholder} fallback={<div class="search-placeholder" />}>
          <Show
            when={!props.showEmptyState}
            fallback={<EmptyState message={props.emptyMessage} />}
          >
            <PosterGrid
              events={props.events}
              loading={props.gridLoading}
              skeletonCount={props.skeletonCount}
              onEventClick={props.onEventClick}
            />
          </Show>
        </Show>
      </Show>
    </div>
  </section>
);

export default LandingEventsSection;
