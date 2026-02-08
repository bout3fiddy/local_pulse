import {
  For,
  Show,
  createContext,
  createEffect,
  createSignal,
  onCleanup,
  onMount,
  type Accessor,
  type JSX,
  useContext,
} from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterCard from './PosterCard';
import PosterCardSkeleton from './PosterCardSkeleton';
import { Button } from '@/components/ui';

const MASONRY_ROW_HEIGHT_VAR = '--masonry-row-height';
const MASONRY_GAP_VAR = '--masonry-gap';
const MASONRY_SPAN_VAR = '--masonry-span';
const MASONRY_FALLBACK_ROW_HEIGHT = 8;
const MASONRY_FALLBACK_GAP = 16;
const MASONRY_MIN_SPAN = 1;

const MasonryResizeContext = createContext<Accessor<number> | null>(null);

interface PosterGridProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

/**
 * Responsive grid layout for poster cards.
 *
 * Uses CSS columns for a masonry-style layout with variable heights.
 * Shows skeleton cards while loading.
 */
function PosterGrid(props: PosterGridProps) {
  const skeletonCount = () => props.skeletonCount ?? 8;
  const [resizeTick, setResizeTick] = createSignal(0);
  let gridRef: HTMLDivElement | undefined;
  let gridObserver: ResizeObserver | null = null;

  const notifyResize = () => setResizeTick((value) => value + 1);

  onMount(() => {
    if (typeof window === 'undefined') return;

    if ('ResizeObserver' in window && gridRef) {
      gridObserver = new ResizeObserver(() => {
        notifyResize();
      });
      gridObserver.observe(gridRef);
    } else {
      window.addEventListener('resize', notifyResize);
    }
  });

  onCleanup(() => {
    if (gridObserver) {
      gridObserver.disconnect();
      gridObserver = null;
    } else {
      window.removeEventListener('resize', notifyResize);
    }
  });

  return (
    <MasonryResizeContext.Provider value={resizeTick}>
      <div ref={gridRef} class="poster-masonry">
        <Show
          when={!props.loading}
          fallback={
            <For each={Array.from({ length: skeletonCount() })}>
              {() => (
                <MasonryItem>
                  <PosterCardSkeleton />
                </MasonryItem>
              )}
            </For>
          }
        >
          <For each={props.events}>
            {(event) => (
              <MasonryItem>
                <PosterCard
                  event={event}
                  onClick={props.onEventClick}
                  onHover={props.onEventHover}
                  hidden={props.activePosterId === event.poster_id}
                />
              </MasonryItem>
            )}
          </For>
        </Show>
      </div>
    </MasonryResizeContext.Provider>
  );
}

interface MasonryItemProps {
  children: JSX.Element;
}

function MasonryItem(props: MasonryItemProps) {
  let itemRef: HTMLDivElement | undefined;
  let resizeObserver: ResizeObserver | null = null;
  const gridResizeTick = useContext(MasonryResizeContext);

  const updateSpan = () => {
    if (!itemRef) return;
    const container = itemRef.parentElement;
    if (!container) return;

    const { rowHeight, rowGap } = getMasonryMetrics(container);
    const height = itemRef.getBoundingClientRect().height;
    const span = Math.max(MASONRY_MIN_SPAN, Math.ceil((height + rowGap) / (rowHeight + rowGap)));

    itemRef.style.setProperty(MASONRY_SPAN_VAR, span.toString());
  };

  createEffect(() => {
    if (gridResizeTick) {
      gridResizeTick();
    }
    updateSpan();
  });

  onMount(() => {
    updateSpan();

    if (typeof window !== 'undefined' && 'ResizeObserver' in window && itemRef) {
      resizeObserver = new ResizeObserver(() => {
        updateSpan();
      });

      resizeObserver.observe(itemRef);
    } else if (typeof window !== 'undefined' && !gridResizeTick) {
      window.addEventListener('resize', updateSpan);
    }
  });

  onCleanup(() => {
    if (resizeObserver) {
      resizeObserver.disconnect();
    } else if (!gridResizeTick) {
      window.removeEventListener('resize', updateSpan);
    }
  });

  return (
    <div ref={itemRef} class="poster-card-wrapper">
      {props.children}
    </div>
  );
}

function getMasonryMetrics(container: Element): { rowHeight: number; rowGap: number } {
  const styles = getComputedStyle(container);
  const rowHeight = parseCssNumber(styles.getPropertyValue(MASONRY_ROW_HEIGHT_VAR));
  const rowGap = parseCssNumber(styles.getPropertyValue(MASONRY_GAP_VAR));

  return {
    rowHeight: rowHeight ?? MASONRY_FALLBACK_ROW_HEIGHT,
    rowGap: rowGap ?? MASONRY_FALLBACK_GAP,
  };
}

function parseCssNumber(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number.parseFloat(value);
  return Number.isNaN(parsed) ? null : parsed;
}

interface EmptyStateProps {
  message?: string;
  action?: JSX.Element;
}

export function EmptyState(props: EmptyStateProps) {
  return (
    <div class="col-span-full flex flex-col items-center justify-center py-16 text-center">
      <div class="size-20 mb-6 rounded-full bg-bg-tertiary flex items-center justify-center">
        <svg class="size-10 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
      <h3 class="text-lg font-semibold text-fg-primary mb-2">No events found</h3>
      <p class="text-fg-tertiary text-sm max-w-md">
        {props.message ?? 'Try adjusting your filters or check back later for new events.'}
      </p>
      <Show when={props.action}>{props.action}</Show>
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
        <svg class="size-10 text-accent-red" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="1.5"
            d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
          />
        </svg>
      </div>
      <h3 class="text-lg font-semibold text-fg-primary mb-2">Failed to load events</h3>
      <p class="text-fg-tertiary text-sm max-w-md mb-4">{props.error}</p>
      <Show when={props.onRetry}>
        <Button variant="ghost" onClick={props.onRetry}>
          Try Again
        </Button>
      </Show>
    </div>
  );
}

export default PosterGrid;
