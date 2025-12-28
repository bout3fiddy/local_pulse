import { For, Show, type JSX } from 'solid-js';
import type { EventSummary } from '@/types/event';
import PosterCard from './PosterCard';
import PosterCardSkeleton from './PosterCardSkeleton';
import { Button } from '@/components/ui';

interface PosterGridProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary) => void;
}

/**
 * Responsive grid layout for poster cards.
 * 
 * Uses CSS Grid with auto-fill and minmax for responsive columns.
 * Shows skeleton cards while loading.
 */
function PosterGrid(props: PosterGridProps) {
  const skeletonCount = () => props.skeletonCount ?? 8;

  return (
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-0 w-full">
      <Show
        when={!props.loading}
        fallback={
          <For each={Array.from({ length: skeletonCount() })}>
            {() => <PosterCardSkeleton />}
          </For>
        }
      >
        <For each={props.events}>
          {(event) => <PosterCard event={event} onClick={props.onEventClick} />}
        </For>
      </Show>
    </div>
  );
}

interface EmptyStateProps {
  message?: string;
  action?: JSX.Element;
}

export function EmptyState(props: EmptyStateProps) {
  return (
    <div class="col-span-full flex flex-col items-center justify-center py-16 text-center">
      <div class="size-20 mb-6 rounded-full bg-bg-tertiary flex items-center justify-center">
        <svg 
          class="size-10 text-fg-tertiary" 
          fill="none" 
          stroke="currentColor" 
          viewBox="0 0 24 24"
        >
          <path 
            stroke-linecap="round" 
            stroke-linejoin="round" 
            stroke-width="1.5" 
            d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M12 12h.01M12 14a2 2 0 100-4 2 2 0 000 4z" 
          />
          <path 
            stroke-linecap="round" 
            stroke-linejoin="round" 
            stroke-width="1.5" 
            d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" 
          />
        </svg>
      </div>
      <h3 class="text-lg font-semibold text-fg-primary mb-2">
        No events found
      </h3>
      <p class="text-fg-tertiary text-sm max-w-md">
        {props.message ?? "Try adjusting your filters or check back later for new events."}
      </p>
      <Show when={props.action}>
        {props.action}
      </Show>
    </div>
  );
}

/**
 * Error state component for when event fetching fails.
 */
export function ErrorState(props: { error: string; onRetry?: () => void }) {
  return (
    <div class="col-span-full flex flex-col items-center justify-center py-16 text-center">
      <div class="size-20 mb-6 rounded-full bg-accent-red/10 flex items-center justify-center">
        <svg 
          class="size-10 text-accent-red" 
          fill="none" 
          stroke="currentColor" 
          viewBox="0 0 24 24"
        >
          <path 
            stroke-linecap="round" 
            stroke-linejoin="round" 
            stroke-width="1.5" 
            d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" 
          />
        </svg>
      </div>
      <h3 class="text-lg font-semibold text-fg-primary mb-2">
        Failed to load events
      </h3>
      <p class="text-fg-tertiary text-sm max-w-md mb-4">
        {props.error}
      </p>
      <Show when={props.onRetry}>
        <Button variant="ghost" onClick={props.onRetry}>
          Try Again
        </Button>
      </Show>
    </div>
  );
}

export default PosterGrid;
