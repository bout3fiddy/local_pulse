import { createResource, Show, createMemo, createSignal } from 'solid-js';
import type { FilterState, DateBucket } from '@/hooks/useFilters';
import type { FilterOptions } from '@/types/event';
import { fetchFilterOptions } from '@/lib/api';

interface FilterBarProps {
  filters: FilterState;
  setCity: (city: string | null) => void;
  setEventType: (type: string | null) => void;
  setGenre: (genre: string | null) => void;
  setDateBucket: (bucket: DateBucket | null) => void;
  clearFilter: (key: keyof FilterState) => void;
  resetFilters: () => void;
  isFiltered: boolean;
}

const DATE_BUCKET_OPTIONS: Array<{ value: DateBucket; label: string }> = [
  { value: 'today', label: 'TODAY' },
  { value: 'tomorrow', label: 'TOMORROW' },
  { value: 'this_weekend', label: 'THIS WEEKEND' },
  { value: 'this_week', label: 'THIS WEEK' },
  { value: 'next_week', label: 'NEXT WEEK' },
  { value: 'this_month', label: 'THIS MONTH' },
];

function FilterBar(props: FilterBarProps) {
  const [filterOptions] = createResource<FilterOptions>(fetchFilterOptions);
  const [showEventPicker, setShowEventPicker] = createSignal(false);
  const [showCityPicker, setShowCityPicker] = createSignal(false);
  const [showDatePicker, setShowDatePicker] = createSignal(false);

  const cityOptions = createMemo(() => {
    const cities = filterOptions()?.cities ?? [];
    return cities.map(city => ({ value: city, label: city.toUpperCase() }));
  });

  const eventTypeOptions = createMemo(() => {
    const types = filterOptions()?.event_types ?? [];
    return types.map(type => ({ value: type, label: type.toUpperCase() }));
  });

  const selectedEventLabel = createMemo(() => {
    if (!props.filters.event_type) return 'PICK EVENT';
    return props.filters.event_type.toUpperCase();
  });

  const selectedCityLabel = createMemo(() => {
    if (!props.filters.city) return 'PICK CITY';
    return props.filters.city.toUpperCase();
  });

  const selectedDateLabel = createMemo(() => {
    if (!props.filters.date_bucket) return 'PICK A DATE';
    const opt = DATE_BUCKET_OPTIONS.find(o => o.value === props.filters.date_bucket);
    return opt?.label ?? 'PICK A DATE';
  });

  const hasActiveFilter = createMemo(() => 
    props.filters.event_type || props.filters.city || props.filters.date_bucket
  );

  return (
    <div 
      id="filters"
      class="flex items-center justify-center gap-2.5 whitespace-nowrap overflow-x-auto scrollbar-hide"
    >
      <div class="flex items-center gap-2.5">
        {/* "Show me" text */}
        <span class="text-white/95 font-medium text-sm font-mono h-9 inline-flex items-center whitespace-nowrap">
          Show me
        </span>

        {/* Event Type Picker */}
        <div class="relative">
          <button
            type="button"
            class={`filter-tag filter-tag-accent ${props.filters.event_type ? 'filter-tag-active' : ''}`}
            onClick={() => setShowEventPicker(!showEventPicker())}
          >
            {selectedEventLabel()}
          </button>
          <Show when={showEventPicker()}>
            <div class="dropdown">
              {eventTypeOptions().map(opt => (
                <button
                  type="button"
                  class={`dropdown-option ${props.filters.event_type === opt.value ? 'dropdown-option-active' : ''}`}
                  onClick={() => {
                    props.setEventType(props.filters.event_type === opt.value ? null : opt.value);
                    setShowEventPicker(false);
                  }}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </Show>
        </div>

        {/* "in" text */}
        <span class="text-white/95 font-medium text-sm font-mono h-9 inline-flex items-center whitespace-nowrap">
          in
        </span>

        {/* City Picker */}
        <div class="relative">
          <button
            type="button"
            class={`filter-tag filter-tag-accent ${props.filters.city ? 'filter-tag-active' : ''}`}
            onClick={() => setShowCityPicker(!showCityPicker())}
          >
            {selectedCityLabel()}
          </button>
          <Show when={showCityPicker()}>
            <div class="dropdown">
              {cityOptions().slice(0, 15).map(opt => (
                <button
                  type="button"
                  class={`dropdown-option ${props.filters.city === opt.value ? 'dropdown-option-active' : ''}`}
                  onClick={() => {
                    props.setCity(props.filters.city === opt.value ? null : opt.value);
                    setShowCityPicker(false);
                  }}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </Show>
        </div>

        {/* "on" text */}
        <span class="text-white/95 font-medium text-sm font-mono h-9 inline-flex items-center whitespace-nowrap">
          on
        </span>

        {/* Date Picker */}
        <div class="relative">
          <button
            type="button"
            class={`filter-tag filter-tag-accent ${props.filters.date_bucket ? 'filter-tag-active' : ''}`}
            onClick={() => setShowDatePicker(!showDatePicker())}
          >
            {selectedDateLabel()}
          </button>
          <Show when={showDatePicker()}>
            <div class="dropdown">
              {DATE_BUCKET_OPTIONS.map(opt => (
                <button
                  type="button"
                  class={`dropdown-option ${props.filters.date_bucket === opt.value ? 'dropdown-option-active' : ''}`}
                  onClick={() => {
                    props.setDateBucket(props.filters.date_bucket === opt.value ? null : opt.value as DateBucket);
                    setShowDatePicker(false);
                  }}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </Show>
        </div>

        {/* "or" separator */}
        <span class="text-white/60 font-medium text-sm font-mono italic px-1">
          or
        </span>

        {/* Add Event Button */}
        <button type="button" class="filter-tag filter-tag-primary">
          ADD EVENT
        </button>

        {/* Login Button */}
        <button 
          type="button" 
          class="inline-flex items-center gap-1.5 px-3 py-1.5 
                 bg-transparent border border-fg-tertiary text-fg-tertiary 
                 font-mono text-xs cursor-pointer transition-all duration-200
                 hover:border-accent-blue hover:text-accent-blue ml-2"
          title="Click to sign in"
        >
          <span class="w-4 h-4">👤</span>
          <span class="whitespace-nowrap">LOGIN</span>
        </button>

        {/* Clear Filters Button */}
        <Show when={hasActiveFilter()}>
          <button
            type="button"
            class="flex items-center justify-center w-7 h-7
                   bg-transparent border border-border text-fg-tertiary
                   text-sm cursor-pointer transition-all duration-200 ml-2
                   hover:border-accent-red hover:text-accent-red"
            onClick={props.resetFilters}
            title="Clear all filters"
          >
            ✕
          </button>
        </Show>
      </div>
    </div>
  );
}

export default FilterBar;
