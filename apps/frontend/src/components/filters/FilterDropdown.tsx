/**
 * Reusable dropdown component for filter selection.
 * 
 * Features:
 * - Accessible with keyboard navigation
 * - Click-outside to close
 * - Optional search/filter within options
 * - Consistent styling with design system
 */

import { createSignal, createEffect, Show, For, onCleanup, type JSX } from 'solid-js';

export interface FilterOption {
  value: string;
  label: string;
  count?: number;
}

interface FilterDropdownProps {
  /** Label shown on the button */
  label: string;
  /** Placeholder when no value selected */
  placeholder?: string;
  /** Currently selected value */
  value: string | null;
  /** Available options */
  options: FilterOption[];
  /** Callback when selection changes */
  onChange: (value: string | null) => void;
  /** Optional icon component */
  icon?: () => JSX.Element;
  /** Whether dropdown is disabled */
  disabled?: boolean;
  /** Enable search within options */
  searchable?: boolean;
}

function FilterDropdown(props: FilterDropdownProps) {
  const [isOpen, setIsOpen] = createSignal(false);
  const [searchQuery, setSearchQuery] = createSignal('');
  let containerRef: HTMLDivElement | undefined;
  let buttonRef: HTMLButtonElement | undefined;

  // Close on click outside
  const handleClickOutside = (e: MouseEvent) => {
    if (containerRef && !containerRef.contains(e.target as Node)) {
      setIsOpen(false);
    }
  };

  // Close on escape key
  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      setIsOpen(false);
      buttonRef?.focus();
    }
  };

  createEffect(() => {
    if (isOpen()) {
      document.addEventListener('mousedown', handleClickOutside);
      document.addEventListener('keydown', handleKeyDown);
    } else {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
      setSearchQuery('');
    }
  });

  onCleanup(() => {
    document.removeEventListener('mousedown', handleClickOutside);
    document.removeEventListener('keydown', handleKeyDown);
  });

  // Filter options based on search
  const filteredOptions = () => {
    const query = searchQuery().toLowerCase();
    if (!query) return props.options;
    return props.options.filter(opt => 
      opt.label.toLowerCase().includes(query) ||
      opt.value.toLowerCase().includes(query)
    );
  };

  // Get display label for current selection
  const displayLabel = () => {
    if (!props.value) return props.placeholder ?? props.label;
    const selected = props.options.find(opt => opt.value === props.value);
    return selected?.label ?? props.value;
  };

  const handleSelect = (value: string | null) => {
    props.onChange(value);
    setIsOpen(false);
    buttonRef?.focus();
  };

  return (
    <div ref={containerRef} class="relative">
      {/* Trigger button */}
      <button
        ref={buttonRef}
        type="button"
        disabled={props.disabled}
        onClick={() => setIsOpen(!isOpen())}
        class={`
          flex items-center gap-2 px-3 py-2 
          bg-bg-secondary border rounded-md
          text-sm font-medium
          transition-all duration-200
          ${props.disabled 
            ? 'opacity-50 cursor-not-allowed border-border text-fg-tertiary' 
            : isOpen()
              ? 'border-accent-primary text-fg-primary ring-1 ring-accent-primary/20'
              : props.value
                ? 'border-accent-primary/50 text-fg-primary hover:border-accent-primary'
                : 'border-border text-fg-secondary hover:border-fg-tertiary hover:text-fg-primary'
          }
        `}
        aria-expanded={isOpen()}
        aria-haspopup="listbox"
      >
        <Show when={props.icon}>
          <span class="text-fg-tertiary">{props.icon!()}</span>
        </Show>
        
        <span class="truncate max-w-[120px]">{displayLabel()}</span>
        
        {/* Chevron */}
        <svg 
          class={`size-4 text-fg-tertiary transition-transform duration-200 ${isOpen() ? 'rotate-180' : ''}`}
          fill="none" 
          stroke="currentColor" 
          viewBox="0 0 24 24"
        >
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {/* Dropdown panel */}
      <Show when={isOpen()}>
        <div 
          class="absolute mt-1 w-56 bg-bg-primary border border-border rounded-md shadow-lg overflow-hidden"
          style={{ "z-index": "var(--z-dropdown)" }}
          role="listbox"
        >
          {/* Search input */}
          <Show when={props.searchable && props.options.length > 5}>
            <div class="p-2 border-b border-border">
              <input
                type="text"
                placeholder="Search..."
                value={searchQuery()}
                onInput={(e) => setSearchQuery(e.currentTarget.value)}
                class="w-full px-2 py-1.5 text-sm bg-bg-secondary border border-border rounded text-fg-primary placeholder:text-fg-tertiary focus:outline-none focus:border-accent-primary focus-visible:ring-2 focus-visible:ring-accent-primary/20"
                autofocus
              />
            </div>
          </Show>

          {/* Options list */}
          <div class="max-h-60 overflow-y-auto">
            {/* Clear option */}
            <Show when={props.value}>
              <button
                type="button"
                onClick={() => handleSelect(null)}
                class="w-full px-3 py-2 text-left text-sm text-fg-tertiary hover:bg-bg-secondary hover:text-fg-primary transition-colors flex items-center gap-2"
              >
                <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
                Clear selection
              </button>
              <div class="border-b border-border" />
            </Show>

            {/* Options */}
            <For each={filteredOptions()}>
              {(option) => (
                <button
                  type="button"
                  onClick={() => handleSelect(option.value)}
                  class={`
                    w-full px-3 py-2 text-left text-sm transition-colors flex items-center justify-between
                    ${option.value === props.value 
                      ? 'bg-accent-primary/10 text-accent-primary' 
                      : 'text-fg-secondary hover:bg-bg-secondary hover:text-fg-primary'
                    }
                  `}
                  role="option"
                  aria-selected={option.value === props.value}
                >
                  <span class="truncate">{option.label}</span>
                  <Show when={option.count !== undefined}>
                    <span class="text-xs text-fg-tertiary ml-2">({option.count})</span>
                  </Show>
                  <Show when={option.value === props.value}>
                    <svg class="size-4 shrink-0 ml-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
                    </svg>
                  </Show>
                </button>
              )}
            </For>

            {/* Empty state */}
            <Show when={filteredOptions().length === 0}>
              <div class="px-3 py-4 text-center text-sm text-fg-tertiary">
                No options found
              </div>
            </Show>
          </div>
        </div>
      </Show>
    </div>
  );
}

export default FilterDropdown;
