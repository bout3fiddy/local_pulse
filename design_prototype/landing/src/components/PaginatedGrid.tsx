import { createSignal, createMemo, createEffect, For, Show } from 'solid-js';
import type { EventData } from '../data';
import PosterCard from './PosterCard';

interface PaginatedGridProps {
  events: EventData[];
  onEventClick?: (event: EventData) => void;
  itemsPerPage?: number;
}

export default function PaginatedGrid(props: PaginatedGridProps) {
  const [currentPage, setCurrentPage] = createSignal(1);
  const itemsPerPage = () => props.itemsPerPage ?? 6;

  createEffect(() => {
    props.events.length;
    setCurrentPage(1);
  });

  const totalPages = createMemo(() =>
    Math.ceil(props.events.length / itemsPerPage())
  );

  const paginatedEvents = createMemo(() => {
    const start = (currentPage() - 1) * itemsPerPage();
    const end = start + itemsPerPage();
    return props.events.slice(start, end);
  });

  const goToPage = (page: number) => {
    if (page >= 1 && page <= totalPages()) {
      setCurrentPage(page);
      document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
    }
  };

  const pageNumbers = createMemo(() => {
    const pages: (number | 'ellipsis')[] = [];
    const total = totalPages();
    const current = currentPage();

    if (total <= 7) {
      for (let i = 1; i <= total; i++) pages.push(i);
    } else {
      pages.push(1);

      if (current > 3) pages.push('ellipsis');

      const start = Math.max(2, current - 1);
      const end = Math.min(total - 1, current + 1);

      for (let i = start; i <= end; i++) pages.push(i);

      if (current < total - 2) pages.push('ellipsis');

      pages.push(total);
    }

    return pages;
  });

  const isEmpty = () => props.events.length === 0;

  return (
    <Show
      when={!isEmpty()}
      fallback={
        <div class="flex flex-col items-center justify-center py-16 text-center">
          <div class="text-4xl mb-4">∅</div>
          <h3 class="text-lg font-medium text-text-light mb-2">No events found</h3>
          <p class="text-sm text-text-muted">Try adjusting your filters to find more events.</p>
        </div>
      }
    >
    <div class="space-y-8">
      <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-8">
        <For each={paginatedEvents()}>
          {(event) => <PosterCard event={event} onClick={props.onEventClick} />}
        </For>
      </div>

      <div class="flex items-center justify-center gap-2">
        <button
          type="button"
          onClick={() => goToPage(currentPage() - 1)}
          disabled={currentPage() === 1}
          class="px-3 py-2 text-sm font-medium rounded-[--radius-md] border border-border text-text-muted hover:text-text hover:border-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          aria-label="Previous page"
        >
          ← Prev
        </button>

        <div class="flex items-center gap-1">
          <For each={pageNumbers()}>
            {(page) => (
              page === 'ellipsis' ? (
                <span class="px-2 text-text-muted">...</span>
              ) : (
                <button
                  type="button"
                  onClick={() => goToPage(page)}
                  class={`w-10 h-10 text-sm font-medium rounded-[--radius-md] transition-colors ${
                    currentPage() === page
                      ? 'bg-accent text-white'
                      : 'text-text-muted hover:text-text hover:bg-bg-subtle'
                  }`}
                >
                  {page}
                </button>
              )
            )}
          </For>
        </div>

        <button
          type="button"
          onClick={() => goToPage(currentPage() + 1)}
          disabled={currentPage() === totalPages()}
          class="px-3 py-2 text-sm font-medium rounded-[--radius-md] border border-border text-text-muted hover:text-text hover:border-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          aria-label="Next page"
        >
          Next →
        </button>
      </div>

      <p class="text-center text-sm text-text-muted">
        Showing {(currentPage() - 1) * itemsPerPage() + 1}-{Math.min(currentPage() * itemsPerPage(), props.events.length)} of {props.events.length} events
      </p>
    </div>
    </Show>
  );
}
