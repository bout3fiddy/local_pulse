import { createSignal, createMemo, For, Show, onMount } from 'solid-js';
import type { CityContextOption } from '@/utils/cityContext';

interface CityListProps {
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
  showSearch?: boolean;
  inline?: boolean;
  autoFocus?: boolean;
}

function CityList(props: CityListProps) {
  const [query, setQuery] = createSignal('');
  const [highlightedIndex, setHighlightedIndex] = createSignal(-1);
  let inputRef: HTMLInputElement | undefined;
  let listRef: HTMLUListElement | undefined;

  const showSearch = () => props.showSearch ?? props.options.length >= 6;

  const filteredOptions = createMemo(() => {
    const q = query().toLowerCase().trim();
    if (!q) return props.options;
    return props.options.filter((o) => o.city.toLowerCase().includes(q));
  });

  const handleSelect = (slug: string | null) => {
    props.onSelectCity(slug);
    setQuery('');
    setHighlightedIndex(-1);
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    const opts = filteredOptions();
    const totalItems = opts.length + 1; // +1 for "All cities"
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev < totalItems - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : totalItems - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const idx = highlightedIndex();
      if (idx === 0) {
        handleSelect(null);
      } else if (idx > 0 && idx <= opts.length) {
        handleSelect(opts[idx - 1].slug);
      }
    }
  };

  onMount(() => {
    if (!props.autoFocus) return;
    requestAnimationFrame(() => {
      if (showSearch()) {
        inputRef?.focus();
        return;
      }
      listRef?.focus();
    });
  });

  return (
    <div class={`city-list${props.inline ? ' city-list--inline' : ''}`}>
      <span class="city-list-label">Select City</span>

      <Show when={showSearch()}>
        <div class="city-list-search">
          <svg class="city-list-search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" />
          </svg>
          <input
            ref={inputRef}
            class="city-list-search-input"
            type="text"
            value={query()}
            placeholder="Search cities..."
            onInput={(e) => {
              setQuery(e.currentTarget.value);
              setHighlightedIndex(-1);
            }}
            onKeyDown={handleKeyDown}
          />
        </div>
      </Show>

      <ul
        ref={listRef}
        class="city-list-options"
        role="listbox"
        aria-label="City options"
        tabIndex={0}
        onKeyDown={handleKeyDown}
      >
        <li
          role="option"
          aria-selected={!props.activeCitySlug}
          class="city-list-option"
          tabIndex={0}
          classList={{
            'city-list-option--active': !props.activeCitySlug,
            'city-list-option--highlighted': highlightedIndex() === 0,
          }}
          onFocus={() => setHighlightedIndex(0)}
          onClick={() => handleSelect(null)}
        >
          <span>All cities</span>
        </li>
        <Show when={filteredOptions().length === 0}>
          <li class="city-list-empty" role="option" aria-disabled="true">
            No cities match your search
          </li>
        </Show>
        <For each={filteredOptions()}>
          {(option, index) => (
            <li
              role="option"
              aria-selected={props.activeCitySlug === option.slug}
              class="city-list-option"
              tabIndex={0}
              classList={{
                'city-list-option--active': props.activeCitySlug === option.slug,
                'city-list-option--highlighted': highlightedIndex() === index() + 1,
              }}
              onFocus={() => setHighlightedIndex(index() + 1)}
              onClick={() => handleSelect(option.slug)}
            >
              <span>{option.city}</span>
              <span class="city-list-option-count">{option.count}</span>
            </li>
          )}
        </For>
      </ul>
    </div>
  );
}

export default CityList;
export type { CityListProps };
