import { For, Show, createEffect, createMemo, createSignal, onCleanup, onMount } from 'solid-js';
import type { EventData } from '../data';
import PosterCard from './PosterCard';

interface PosterGridProps {
  events: EventData[];
  filters: string[];
}

interface FilterPanelProps {
  open: boolean;
  filters: string[];
  selected: string;
  onSelect: (filter: string) => void;
}

interface PosterMasonryProps {
  events: EventData[];
  columnCount: number;
  columnWidth: number;
  gap: number;
  layoutKey: string;
}

interface PosterGridState {
  filtersOpen: () => boolean;
  toggleFilters: () => void;
  selectedFilter: () => string;
  selectFilter: (filter: string) => void;
  filteredEvents: () => EventData[];
  columnCount: () => number;
  columnWidth: () => number;
  layoutKey: () => string;
  setContainerRef: (node: HTMLDivElement) => void;
}

type RectMap = Map<string, DOMRect>;

const PANEL_WIDTH = 240;
const GRID_GAP = 24;
const MIN_COLUMN_WIDTH = 220;
const MAX_COLUMN_WIDTH = 320;
const ANIMATION_DURATION = 420;
const ANIMATION_EASING = 'cubic-bezier(0.2, 0.8, 0.2, 1)';
const COLUMN_BREAKPOINTS = [
  { width: 1500, columns: 5 },
  { width: 1200, columns: 4 },
  { width: 900, columns: 3 },
  { width: 640, columns: 2 },
];

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max);

const getAvailableWidth = (containerWidth: number, panelOpen: boolean) => {
  const offset = panelOpen ? PANEL_WIDTH + GRID_GAP : 0;
  return Math.max(0, containerWidth - offset);
};

const getColumnCount = (width: number) => {
  for (const breakpoint of COLUMN_BREAKPOINTS) {
    if (width >= breakpoint.width) return breakpoint.columns;
  }
  return 1;
};

const getColumnWidth = (width: number, columns: number) => {
  if (columns <= 1) return Math.max(MIN_COLUMN_WIDTH, width);
  const raw = (width - GRID_GAP * (columns - 1)) / columns;
  return clamp(Math.floor(raw), MIN_COLUMN_WIDTH, MAX_COLUMN_WIDTH);
};

const matchesFilter = (event: EventData, filter: string) => {
  if (filter === 'All') return true;
  return event.type === filter || event.city === filter;
};

const readRects = (items: Map<string, HTMLElement>): RectMap => {
  const rects: RectMap = new Map();
  items.forEach((node, id) => rects.set(id, node.getBoundingClientRect()));
  return rects;
};

const animateRects = (first: RectMap, last: RectMap, items: Map<string, HTMLElement>) => {
  last.forEach((lastRect, id) => {
    const firstRect = first.get(id);
    const node = items.get(id);
    if (!firstRect || !node) return;
    const dx = firstRect.left - lastRect.left;
    const dy = firstRect.top - lastRect.top;
    if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
    node.animate(
      [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'translate(0, 0)' }],
      { duration: ANIMATION_DURATION, easing: ANIMATION_EASING },
    );
  });
};

const useFlipAnimation = (items: Map<string, HTMLElement>, track: () => unknown[]) => {
  let lastRects: RectMap | null = null;
  let raf = 0;
  const schedule = () => {
    if (raf) cancelAnimationFrame(raf);
    raf = requestAnimationFrame(() => {
      const nextRects = readRects(items);
      if (lastRects) animateRects(lastRects, nextRects, items);
      lastRects = nextRects;
    });
  };
  createEffect(() => {
    track();
    schedule();
  });
  onCleanup(() => {
    if (raf) cancelAnimationFrame(raf);
  });
};

const useContainerWidth = () => {
  const [width, setWidth] = createSignal(0);
  let ref!: HTMLDivElement;
  const setRef = (node: HTMLDivElement) => {
    ref = node;
  };
  onMount(() => {
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      setWidth(entry.contentRect.width);
    });
    observer.observe(ref);
    setWidth(ref.clientWidth);
    onCleanup(() => observer.disconnect());
  });
  return { width, setRef };
};

const createPosterGridState = (props: PosterGridProps): PosterGridState => {
  const [filtersOpen, setFiltersOpen] = createSignal(false);
  const [selectedFilter, setSelectedFilter] = createSignal(props.filters[0] ?? 'All');
  const { width, setRef } = useContainerWidth();
  const filteredEvents = createMemo(() =>
    props.events.filter((event) => matchesFilter(event, selectedFilter())),
  );
  const availableWidth = createMemo(() => getAvailableWidth(width(), filtersOpen()));
  const columnCount = createMemo(() => getColumnCount(availableWidth()));
  const columnWidth = createMemo(() => getColumnWidth(availableWidth(), columnCount()));
  const layoutKey = createMemo(
    () => `${columnCount()}-${columnWidth()}-${filtersOpen()}-${selectedFilter()}`,
  );
  return {
    filtersOpen,
    toggleFilters: () => setFiltersOpen((open) => !open),
    selectedFilter,
    selectFilter: (filter: string) => setSelectedFilter(filter),
    filteredEvents,
    columnCount,
    columnWidth,
    layoutKey,
    setContainerRef: setRef,
  };
};

function FilterPanel(props: FilterPanelProps) {
  return (
    <aside
      class={`filter-panel ${props.open ? 'is-open pointer-events-auto' : 'pointer-events-none'} relative z-20 overflow-hidden`}
      style={{ '--panel-width': `${PANEL_WIDTH}px` }}
    >
      <div class="filter-panel-content pointer-events-auto bg-bg-card border border-border-subtle rounded-[--radius-md] shadow-[--shadow-soft] p-5 sticky top-24">
        <h3 class="text-sm font-semibold text-text-light mb-4">Filters</h3>
        <div class="flex flex-col gap-3">
          <For each={props.filters}>
            {(filter) => (
              <button
                type="button"
                onClick={() => props.onSelect(filter)}
                class={`flex items-center justify-between text-sm transition-colors ${
                  props.selected === filter ? 'text-text-light' : 'text-text-muted hover:text-text-light'
                }`}
              >
                <span>{filter}</span>
                <span
                  class={`w-4 h-4 rounded-full border ${
                    props.selected === filter ? 'border-accent bg-accent' : 'border-border'
                  }`}
                />
              </button>
            )}
          </For>
        </div>
      </div>
    </aside>
  );
}

function PosterMasonry(props: PosterMasonryProps) {
  const itemRefs = new Map<string, HTMLElement>();
  const register = (id: string) => (node: HTMLDivElement) => {
    itemRefs.set(id, node);
    onCleanup(() => itemRefs.delete(id));
  };
  useFlipAnimation(itemRefs, () => [props.layoutKey, props.events.length]);
  return (
    <div
      class="masonry-grid"
      style={{
        '--masonry-cols': props.columnCount,
        '--masonry-gap': `${props.gap}px`,
        '--masonry-col-width': `${props.columnWidth}px`,
      }}
    >
      <For each={props.events}>
        {(event) => (
          <div ref={register(event.id)} class="masonry-item poster-anim">
            <PosterCard event={event} />
          </div>
        )}
      </For>
    </div>
  );
}

function PosterGridLayout(props: PosterGridState & { filters: string[] }) {
  return (
    <section class="relative">
      <button
        type="button"
        onClick={props.toggleFilters}
        aria-expanded={props.filtersOpen()}
        aria-label="Toggle filters"
        class="absolute -top-2 left-0 z-20 w-11 h-11 rounded-full bg-bg-card border border-border shadow-[--shadow-soft] flex items-center justify-center text-text-light hover:border-accent hover:text-accent transition-colors"
      >
        <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M4 6h16M6 12h12M10 18h4" />
        </svg>
      </button>

      <div
        ref={props.setContainerRef}
        class={`flex items-start pt-6 ${props.filtersOpen() ? 'gap-6' : 'gap-0'}`}
      >
        <FilterPanel
          open={props.filtersOpen()}
          filters={props.filters}
          selected={props.selectedFilter()}
          onSelect={props.selectFilter}
        />
        <div class="flex-1 min-w-0">
          <PosterMasonry
            events={props.filteredEvents()}
            columnCount={props.columnCount()}
            columnWidth={props.columnWidth()}
            gap={GRID_GAP}
            layoutKey={props.layoutKey()}
          />
        </div>
      </div>

      <Show when={props.filtersOpen()}>
        <button
          type="button"
          class="fixed inset-0 bg-black/40 z-10 md:hidden"
          onClick={() => props.toggleFilters()}
          aria-label="Close filters"
        />
      </Show>
    </section>
  );
}

export default function PosterGrid(props: PosterGridProps) {
  const state = createPosterGridState(props);
  return <PosterGridLayout {...state} filters={props.filters} />;
}
