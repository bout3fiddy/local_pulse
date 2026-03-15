import { Popover } from '@kobalte/core/popover';
import { createSignal, createMemo, For, Show, type JSX } from 'solid-js';
import type { CityContextOption } from '@/utils/cityContext';

interface CityPickerPopoverProps {
  trigger: JSX.Element;
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
}

function CityPickerPopover(props: CityPickerPopoverProps) {
  const [open, setOpen] = createSignal(false);
  const [query, setQuery] = createSignal('');
  const [highlightedIndex, setHighlightedIndex] = createSignal(-1);
  let inputRef: HTMLInputElement | undefined;
  let listRef: HTMLUListElement | undefined;

  const filteredOptions = createMemo(() => {
    const q = query().toLowerCase().trim();
    if (!q) return props.options;
    return props.options.filter((o) => o.city.toLowerCase().includes(q));
  });

  const resetState = () => {
    setQuery('');
    setHighlightedIndex(-1);
  };

  const handleSelect = (slug: string | null) => {
    props.onSelectCity(slug);
    handleOpenChange(false);
  };

  const handleOpenChange = (open: boolean) => {
    setOpen(open);
    if (!open) resetState();
    if (open) {
      requestAnimationFrame(() => {
        if (showSearch()) {
          inputRef?.focus();
          return;
        }
        listRef?.focus();
      });
    }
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

  const showSearch = () => props.options.length >= 6;

  return (
    <Popover
      gutter={12}
      placement="bottom-end"
      open={open()}
      onOpenChange={handleOpenChange}
    >
      <Popover.Trigger class="city-picker-popover-trigger" as="div">
        {props.trigger}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content class="city-picker-popover-content">
          <div class="city-picker-popover-header">
            <h2 class="modal-section-title">Select City</h2>
            <Popover.CloseButton class="close-btn" aria-label="Close" />
          </div>

          <Show when={showSearch()}>
            <div class="city-picker-popover-search">
              <input
                ref={inputRef}
                class="city-picker-modal-input"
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
            class="city-picker-modal-list"
            role="listbox"
            aria-label="City options"
            tabIndex={0}
            onKeyDown={handleKeyDown}
          >
            <Popover.CloseButton
              as="li"
              role="option"
              aria-selected={!props.activeCitySlug}
              class="city-picker-modal-option"
              tabIndex={0}
              classList={{
                'city-picker-modal-option--active': !props.activeCitySlug,
                'city-picker-modal-option--highlighted': highlightedIndex() === 0,
              }}
              onFocus={() => setHighlightedIndex(0)}
              onClick={() => handleSelect(null)}
            >
              <span>All cities</span>
            </Popover.CloseButton>
            <Show when={filteredOptions().length === 0}>
              <li class="city-picker-modal-empty" role="option" aria-disabled="true">
                No cities match your search
              </li>
            </Show>
            <For each={filteredOptions()}>
              {(option, index) => (
                <Popover.CloseButton
                  as="li"
                  role="option"
                  aria-selected={props.activeCitySlug === option.slug}
                  class="city-picker-modal-option"
                  tabIndex={0}
                  classList={{
                    'city-picker-modal-option--active': props.activeCitySlug === option.slug,
                    'city-picker-modal-option--highlighted': highlightedIndex() === index() + 1,
                  }}
                  onFocus={() => setHighlightedIndex(index() + 1)}
                  onClick={() => handleSelect(option.slug)}
                >
                  <span>{option.city}</span>
                  <span class="city-picker-modal-option-count">{option.count}</span>
                </Popover.CloseButton>
              )}
            </For>
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover>
  );
}

export default CityPickerPopover;
