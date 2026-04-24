import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import { EmptyState, ErrorState } from '@/components/PosterGrid';
import EventGallery from '@/components/EventGallery';
import type { EventSummary } from '@localpulse/api-contracts';
import type { ExpansionOpenOptions } from '@/types/expansion';
import type { PaginationHandle } from '@/hooks/useInfiniteScrollPagination';

interface LandingEventsSectionSearchModel {
  active: boolean;
  view: boolean;
  loading: boolean;
  animating: boolean;
  query: string;
  errorMessage: string | null;
  emptyMessage?: string;
  onClear?: () => void;
}

interface LandingEventsSectionProps {
  events: EventSummary[];
  gridLoading: boolean;
  baselineErrorMessage: string | null;
  showEmptyState: boolean;
  search: LandingEventsSectionSearchModel;
  skeletonCount: number;
  onEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  onCalendarClick?: (event: EventSummary) => void;
  onRetry: () => void;
  onInfiniteScrollChange?: (enabled: boolean) => void;
  onPaginationReady?: (api: PaginationHandle) => void;
  onLoadMore?: () => void;
  filterKey?: unknown;
  activePosterId?: string | null;
}

const SearchMessage: Component<{ message: string; loading?: boolean }> = (props) => (
  <div class="search-message">
    <p>{props.message}</p>
    <Show when={props.loading}>
      <div class="mt-6 flex justify-center" aria-hidden="true">
        <span class="search-grid-overlay-bar" />
      </div>
    </Show>
  </div>
);

const LandingEventsSection: Component<LandingEventsSectionProps> = (props) => {
  const search = () => props.search;

  return (
    <section id="events" class="landing-events">
      <div class="landing-events-inner">
        <Show when={search().active && search().errorMessage}>
          <SearchMessage message={search().errorMessage ?? 'Search failed.'} />
        </Show>
        <Show
          when={!search().active && props.baselineErrorMessage}
          fallback={(
            <Show
              when={!props.showEmptyState}
              fallback={
                <EmptyState
                  message={search().emptyMessage}
                  searchQuery={search().active ? search().query : undefined}
                  onClearSearch={search().active ? search().onClear : undefined}
                  loading={search().active && search().loading}
                />
              }
            >
              <EventGallery
                events={props.events}
                loading={props.gridLoading}
                skeletonCount={props.skeletonCount}
                onEventClick={props.onEventClick}
                onEventHover={props.onEventHover}
                onCalendarClick={props.onCalendarClick}
                overlayLoading={search().active && search().loading}
                animate={search().animating}
                activePosterId={props.activePosterId}
                onInfiniteScrollChange={props.onInfiniteScrollChange}
                onPaginationReady={props.onPaginationReady}
                onLoadMore={props.onLoadMore}
                filterKey={props.filterKey}
              />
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
};

export default LandingEventsSection;
