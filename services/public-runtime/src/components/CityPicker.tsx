import { createSignal, createMemo, For, Show, onCleanup, type JSX } from 'solid-js';
import type { CityContextOption } from '@/utils/cityContext';

interface CityPickerProps {
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
}

function CityPicker(props: CityPickerProps): JSX.Element {
  const [open, setOpen] = createSignal(false);
  const [query, setQuery] = createSignal('');
  const [highlightedIndex, setHighlightedIndex] = createSignal(-1);
  let containerRef: HTMLDivElement | undefined;
  let inputRef: HTMLInputElement | undefined;

  const activeCity = createMemo(() =>
    props.options.find((o) => o.slug === props.activeCitySlug) ?? null
  );

  const filteredOptions = createMemo(() => {
    const q = query().toLowerCase().trim();
    if (!q) return props.options;
    return props.options.filter((o) => o.city.toLowerCase().includes(q));
  });

  const openDropdown = () => {
    setOpen(true);
    setHighlightedIndex(-1);
  };

  const closeDropdown = () => {
    setOpen(false);
    setQuery('');
    setHighlightedIndex(-1);
  };

  const handleSelect = (slug: string | null) => {
    props.onSelectCity(slug);
    closeDropdown();
  };

  const handleClear = (e: MouseEvent) => {
    e.stopPropagation();
    props.onSelectCity(null);
    closeDropdown();
  };

  const handleTriggerClick = () => {
    if (open()) {
      closeDropdown();
    } else {
      openDropdown();
      // Focus the input after opening so the user can type immediately.
      queueMicrotask(() => inputRef?.focus());
    }
  };

  const handleInputChange = (value: string) => {
    setQuery(value);
    setHighlightedIndex(-1);
    if (!open()) openDropdown();
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    const opts = filteredOptions();
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!open()) {
        openDropdown();
        return;
      }
      setHighlightedIndex((prev) => (prev < opts.length - 1 ? prev + 1 : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!open()) return;
      setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : opts.length - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (!open()) {
        openDropdown();
        return;
      }
      const idx = highlightedIndex();
      if (idx >= 0 && idx < opts.length) {
        handleSelect(opts[idx].slug);
      }
    } else if (e.key === 'Escape') {
      closeDropdown();
    }
  };

  // Close on outside click
  const handleDocumentClick = (e: MouseEvent) => {
    if (!open()) return;
    if (containerRef && !containerRef.contains(e.target as Node)) {
      closeDropdown();
    }
  };

  if (typeof document !== 'undefined') {
    document.addEventListener('mousedown', handleDocumentClick);
    onCleanup(() => document.removeEventListener('mousedown', handleDocumentClick));
  }

  return (
    <div
      ref={containerRef}
      class="city-picker"
      classList={{ 'city-picker--open': open() }}
      data-testid="city-picker"
    >
      <div
        class="city-picker-trigger"
        role="combobox"
        aria-expanded={open()}
        aria-haspopup="listbox"
        aria-label="Select a city"
        tabIndex={0}
        onClick={handleTriggerClick}
        onKeyDown={(e) => {
          // Only handle keys when the input is not rendered (dropdown closed).
          // When open, the input element handles keyboard events directly.
          if (!open()) handleKeyDown(e);
        }}
      >
        <svg class="city-picker-trigger-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <circle cx="11" cy="11" r="8" />
          <line x1="21" y1="21" x2="16.65" y2="16.65" />
        </svg>

        <Show
          when={open()}
          fallback={
            <Show
              when={activeCity()}
              fallback={<span class="city-picker-active-label" style={{ color: 'var(--color-fg-tertiary)' }}>All cities</span>}
            >
              {(city) => (
                <span class="city-picker-active-label">{city().city}</span>
              )}
            </Show>
          }
        >
          <input
            ref={inputRef}
            class="city-picker-input"
            type="text"
            value={query()}
            placeholder="Search cities..."
            onInput={(e) => handleInputChange(e.currentTarget.value)}
            onKeyDown={handleKeyDown}
            data-testid="city-picker-input"
          />
        </Show>

        <Show when={props.activeCitySlug && !open()}>
          <button
            type="button"
            class="city-picker-clear"
            aria-label="Clear city selection"
            onClick={handleClear}
            data-testid="city-picker-clear"
          >
            <svg class="city-picker-clear-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </Show>

        <svg class="city-picker-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </div>

      <Show when={open()}>
        <ul
          class="city-picker-dropdown"
          role="listbox"
          aria-label="City options"
          data-testid="city-picker-dropdown"
        >
          <Show when={filteredOptions().length === 0}>
            <li class="city-picker-empty" role="option" aria-disabled="true">
              No cities match your search
            </li>
          </Show>
          <For each={filteredOptions()}>
            {(option, index) => (
              <li
                role="option"
                aria-selected={props.activeCitySlug === option.slug}
                class="city-picker-option"
                classList={{
                  'city-picker-option--active': props.activeCitySlug === option.slug,
                  'city-picker-option--highlighted': highlightedIndex() === index(),
                }}
                onClick={() => handleSelect(option.slug)}
                data-testid={`city-picker-option-${option.slug}`}
              >
                <span>{option.city}</span>
                <span class="city-picker-option-count">{option.count}</span>
              </li>
            )}
          </For>
        </ul>
      </Show>
    </div>
  );
}

export default CityPicker;
