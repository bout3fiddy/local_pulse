/**
 * Active filters display with clear buttons.
 * Shows currently applied filters as removable badges.
 */

import { Show, For } from 'solid-js';
import type { FilterState } from '@/hooks/useFilters';

interface ActiveFilter {
  key: keyof FilterState;
  label: string;
  value: string;
}

interface ActiveFiltersProps {
  filters: FilterState;
  onClear: (key: keyof FilterState) => void;
  onReset: () => void;
}

/**
 * Format filter key for display.
 */
function formatFilterLabel(key: keyof FilterState): string {
  const labels: Record<keyof FilterState, string> = {
    city: 'City',
    event_type: 'Type',
    genre: 'Genre',
    venue: 'Venue',
    date_bucket: 'When',
  };
  return labels[key];
}

/**
 * Format filter value for display.
 */
function formatFilterValue(key: keyof FilterState, value: string): string {
  if (key === 'date_bucket') {
    const dateLabels: Record<string, string> = {
      today: 'Today',
      tomorrow: 'Tomorrow',
      this_week: 'This Week',
      this_weekend: 'This Weekend',
      next_week: 'Next Week',
      this_month: 'This Month',
    };
    return dateLabels[value] ?? value;
  }
  
  // Capitalize first letter
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function ActiveFilters(props: ActiveFiltersProps) {
  const activeFilters = (): ActiveFilter[] => {
    const filters: ActiveFilter[] = [];
    const state = props.filters;
    
    if (state.city) {
      filters.push({ key: 'city', label: formatFilterLabel('city'), value: formatFilterValue('city', state.city) });
    }
    if (state.event_type) {
      filters.push({ key: 'event_type', label: formatFilterLabel('event_type'), value: formatFilterValue('event_type', state.event_type) });
    }
    if (state.genre) {
      filters.push({ key: 'genre', label: formatFilterLabel('genre'), value: formatFilterValue('genre', state.genre) });
    }
    if (state.venue) {
      filters.push({ key: 'venue', label: formatFilterLabel('venue'), value: formatFilterValue('venue', state.venue) });
    }
    if (state.date_bucket && state.date_bucket !== 'all') {
      filters.push({ key: 'date_bucket', label: formatFilterLabel('date_bucket'), value: formatFilterValue('date_bucket', state.date_bucket) });
    }
    
    return filters;
  };

  return (
    <Show when={activeFilters().length > 0}>
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-xs text-fg-tertiary font-medium">Active:</span>
        
        <For each={activeFilters()}>
          {(filter) => (
            <span class="inline-flex items-center gap-1 px-2 py-1 bg-accent-primary/10 border border-accent-primary/20 rounded text-xs text-accent-primary">
              <span class="text-fg-tertiary">{filter.label}:</span>
              <span class="font-medium">{filter.value}</span>
              <button
                type="button"
                onClick={() => props.onClear(filter.key)}
                class="ml-1 p-0.5 hover:bg-accent-primary/20 rounded transition-colors"
                aria-label={`Clear ${filter.label} filter`}
              >
                <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </span>
          )}
        </For>
        
        <Show when={activeFilters().length > 1}>
          <button
            type="button"
            onClick={props.onReset}
            class="text-xs text-fg-tertiary hover:text-fg-secondary transition-colors underline underline-offset-2"
          >
            Clear all
          </button>
        </Show>
      </div>
    </Show>
  );
}

export default ActiveFilters;
