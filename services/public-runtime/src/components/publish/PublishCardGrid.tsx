import { createMemo, createSignal, For, onCleanup, Show } from 'solid-js';
import type { PublishItem } from '@/pages/publish/publishTypes';
import { getPosterGridItemsPerPageForViewport } from '@/components/posterGridUtils';
import { useInfiniteScrollPagination } from '@/hooks/useInfiniteScrollPagination';
import PublishCard from './PublishCard';

interface PublishCardGridProps {
  items: PublishItem[];
  loading: boolean;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
}

const GRID_ITEM_CLASS = 'flex-shrink flex-grow basis-[280px] max-w-[336px] min-w-[260px]';
const SKELETON_COUNT = 4;

function PublishCardGrid(props: PublishCardGridProps) {
  const [resizeTick, setResizeTick] = createSignal(0);

  let resizeRaf = 0;
  const handleResize = () => {
    cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(() => setResizeTick((v) => v + 1));
  };
  if (typeof window !== 'undefined') {
    window.addEventListener('resize', handleResize);
    onCleanup(() => {
      window.removeEventListener('resize', handleResize);
      cancelAnimationFrame(resizeRaf);
    });
  }

  const itemsPerPage = createMemo(() => {
    resizeTick();
    const w = typeof window !== 'undefined' ? window.innerWidth : 1280;
    const landscape = typeof window !== 'undefined' ? window.innerWidth > window.innerHeight : true;
    return getPosterGridItemsPerPageForViewport(w, landscape);
  });

  const pagination = useInfiniteScrollPagination({
    items: () => props.items,
    itemsPerPage,
    loading: () => props.loading,
  });

  return (
    <Show
      when={!props.loading || props.items.length > 0}
      fallback={<GridSkeleton />}
    >
      <Show
        when={props.items.length > 0}
        fallback={
          <div class="flex items-center justify-center py-16">
            <p class="text-[#857A70] font-mono text-sm">No posters found</p>
          </div>
        }
      >
        <div class="flex flex-wrap gap-5">
          <For each={pagination.visibleItems()}>
            {(item) => (
              <div class={GRID_ITEM_CLASS}>
                <PublishCard
                  item={item}
                  onDelete={props.onDelete}
                  onRetry={props.onRetry}
                />
              </div>
            )}
          </For>
        </div>
        <Show when={pagination.showMoreButton()}>
          <div class="poster-grid-show-more">
            <button
              type="button"
              class="poster-grid-show-more-btn"
              onClick={pagination.handleShowMore}
            >
              Show More
            </button>
          </div>
        </Show>
        <Show when={pagination.infiniteScrollEnabled() && pagination.hasMore()}>
          <div
            ref={(el) => {
              if (pagination.infiniteScrollEnabled() && pagination.hasMore()) {
                pagination.setupSentinelObserver(el);
              }
            }}
            class="h-1"
            aria-hidden="true"
          />
        </Show>
      </Show>
    </Show>
  );
}

function GridSkeleton() {
  return (
    <div class="flex flex-wrap gap-5">
      <For each={Array.from({ length: SKELETON_COUNT })}>
        {() => (
          <div class={GRID_ITEM_CLASS}>
            <div class="flex flex-col rounded-[10px] overflow-clip bg-white border border-[#1F181414] animate-pulse">
              <div class="aspect-[319/280] bg-[var(--color-bg-secondary)]" />
              <div class="p-[14px] space-y-2">
                <div class="h-5 bg-[var(--color-bg-secondary)] rounded w-3/4" />
                <div class="h-4 bg-[var(--color-bg-secondary)] rounded w-1/2" />
              </div>
            </div>
          </div>
        )}
      </For>
    </div>
  );
}

export default PublishCardGrid;
