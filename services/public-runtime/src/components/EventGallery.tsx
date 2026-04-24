import { Show } from 'solid-js';
import type { Component } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import type { PaginationHandle } from '@/hooks/useInfiniteScrollPagination';

interface EventGalleryProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  onCalendarClick?: (event: EventSummary) => void;
  errorMessage?: string | null;
  onRetry?: () => void;
  showEmptyState?: boolean;
  emptyMessage?: string;
  animate?: boolean;
  overlayLoading?: boolean;
  class?: string;
  activePosterId?: string | null;
  onInfiniteScrollChange?: (enabled: boolean) => void;
  onPaginationReady?: (api: PaginationHandle) => void;
  onLoadMore?: () => void;
  filterKey?: unknown;
}

/**
 * Shared grid/carousel display for event lists.
 * Handles loading, optional empty states, and overlay loading indicators.
 */
const EventGallery: Component<EventGalleryProps> = (props) => {
  const showEmpty = () =>
    Boolean(props.showEmptyState) && !props.loading && props.events.length === 0;

  return (
    <Show
      when={!props.errorMessage}
      fallback={(
        <ErrorState
          error={props.errorMessage ?? 'Failed to load events'}
          onRetry={props.onRetry}
        />
      )}
    >
      <Show
        when={!showEmpty()}
        fallback={<EmptyState message={props.emptyMessage} />}
      >
        <div
          class={`search-grid-shell ${props.class ?? ''}`}
          classList={{ 'search-grid-shell--animate': props.animate }}
        >
          <PosterGrid
            events={props.events}
            loading={props.loading}
            skeletonCount={props.skeletonCount}
            onEventClick={props.onEventClick}
            onEventHover={props.onEventHover}
            onCalendarClick={props.onCalendarClick}
            activePosterId={props.activePosterId}
            onInfiniteScrollChange={props.onInfiniteScrollChange}
            onPaginationReady={props.onPaginationReady}
            onLoadMore={props.onLoadMore}
            filterKey={props.filterKey}
          />
          <Show when={props.overlayLoading}>
            <div class="search-grid-overlay" aria-hidden="true">
              <span class="search-grid-overlay-bar" />
            </div>
          </Show>
        </div>
      </Show>
    </Show>
  );
};

export default EventGallery;
