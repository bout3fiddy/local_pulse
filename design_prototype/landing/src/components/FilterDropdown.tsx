import { createSignal, createEffect, Show, For, onCleanup } from 'solid-js';

interface FilterDropdownProps {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
  searchable?: boolean;
}

export default function FilterDropdown(props: FilterDropdownProps) {
  const [isOpen, setIsOpen] = createSignal(false);
  const [searchQuery, setSearchQuery] = createSignal('');
  let containerRef: HTMLDivElement | undefined;
  let buttonRef: HTMLButtonElement | undefined;

  const handleClickOutside = (e: MouseEvent) => {
    if (containerRef && !containerRef.contains(e.target as Node)) {
      setIsOpen(false);
    }
  };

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

  const filteredOptions = () => {
    const query = searchQuery().toLowerCase();
    if (!query) return props.options;
    return props.options.filter(opt => opt.toLowerCase().includes(query));
  };

  const displayLabel = () => {
    const allLabel = props.options[0];
    if (props.value === allLabel) return props.label;
    return props.value;
  };

  const hasSelection = () => props.value !== props.options[0];

  const handleSelect = (value: string) => {
    props.onChange(value);
    setIsOpen(false);
    buttonRef?.focus();
  };

  return (
    <div ref={containerRef} class="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setIsOpen(!isOpen())}
        class={`
          inline-flex items-center gap-1.5
          px-3 py-1.5
          text-sm
          border rounded-[--radius-sm]
          transition-all duration-150
          focus:outline-none focus:ring-2 focus:ring-accent focus:ring-offset-2 focus:ring-offset-bg
          ${isOpen()
            ? 'border-accent text-accent'
            : hasSelection()
              ? 'border-accent/50 text-text-light bg-accent-soft'
              : 'border-border text-text-muted hover:border-accent hover:text-accent'
          }
        `}
        aria-expanded={isOpen()}
        aria-haspopup="listbox"
      >
        <span class="truncate max-w-[100px]">{displayLabel()}</span>
        <svg
          class={`w-3 h-3 transition-transform duration-150 ${isOpen() ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      <Show when={isOpen()}>
        <div
          class="absolute top-full left-0 mt-1 min-w-[180px] max-h-[280px] overflow-hidden bg-bg-card border border-border rounded-[--radius-md] shadow-lg z-50"
          role="listbox"
        >
          <Show when={props.searchable && props.options.length > 6}>
            <div class="border-b border-border">
              <input
                type="text"
                placeholder="Search..."
                value={searchQuery()}
                onInput={(e) => setSearchQuery(e.currentTarget.value)}
                class="w-full px-3 py-2 bg-bg-subtle text-sm font-mono text-text-light placeholder:text-text-muted/50 focus:outline-none"
                autofocus
              />
            </div>
          </Show>

          <div class="max-h-[240px] overflow-y-auto">
            <For each={filteredOptions()}>
              {(option) => (
                <button
                  type="button"
                  onClick={() => handleSelect(option)}
                  class={`
                    w-full px-3 py-2
                    text-left text-sm font-mono
                    transition-colors
                    flex items-center justify-between
                    ${option === props.value
                      ? 'bg-accent-soft text-accent'
                      : 'text-text-muted hover:bg-bg-subtle hover:text-text-light'
                    }
                  `}
                  role="option"
                  aria-selected={option === props.value}
                >
                  <span class="truncate">{option}</span>
                  <Show when={option === props.value}>
                    <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
                    </svg>
                  </Show>
                </button>
              )}
            </For>

            <Show when={filteredOptions().length === 0}>
              <div class="px-3 py-4 text-center text-sm text-text-muted">
                No options found
              </div>
            </Show>
          </div>
        </div>
      </Show>
    </div>
  );
}
