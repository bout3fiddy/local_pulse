import { For, Show } from 'solid-js';
import type { PublishItem } from '@/pages/publish/publishTypes';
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
          <For each={props.items}>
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
