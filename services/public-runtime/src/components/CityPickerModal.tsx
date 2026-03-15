import { createSignal, createMemo, For, Show, type JSX } from 'solid-js';
import type { CityContextOption } from '@/utils/cityContext';
import ModalShell from '@/components/ui/ModalShell';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';

interface CityPickerModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
}

function CityPickerModal(props: CityPickerModalProps): JSX.Element {
  const [query, setQuery] = createSignal('');
  const [highlightedIndex, setHighlightedIndex] = createSignal(-1);
  let inputRef: HTMLInputElement | undefined;

  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'sm',
      mobileSheet: true,
      scrollable: true,
    });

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
    resetState();
    props.onOpenChange(false);
  };

  const handleOpenChange = (open: boolean) => {
    if (!open) resetState();
    props.onOpenChange(open);
  };

  // Index -1 = nothing highlighted, 0 = "All cities", 1+ = filteredOptions()[idx - 1]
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
        handleSelect(null); // "All cities"
      } else if (idx > 0 && idx <= opts.length) {
        handleSelect(opts[idx - 1].slug);
      }
    }
  };

  return (
    <ModalShell open={props.open} onOpenChange={handleOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between mb-4 px-6 pt-4">
        <h2 class="modal-section-title">Select City</h2>
        <button
          type="button"
          onClick={() => handleOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>

      <div class="px-6 pb-2">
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
          data-testid="city-picker-modal-input"
        />
      </div>

      <ul
        class="city-picker-modal-list"
        role="listbox"
        aria-label="City options"
        data-testid="city-picker-modal-list"
      >
        <li
          role="option"
          aria-selected={!props.activeCitySlug}
          class="city-picker-modal-option"
          classList={{
            'city-picker-modal-option--active': !props.activeCitySlug,
            'city-picker-modal-option--highlighted': highlightedIndex() === 0,
          }}
          onClick={() => handleSelect(null)}
        >
          <span>All cities</span>
        </li>
        <Show when={filteredOptions().length === 0}>
          <li class="city-picker-modal-empty" role="option" aria-disabled="true">
            No cities match your search
          </li>
        </Show>
        <For each={filteredOptions()}>
          {(option, index) => (
            <li
              role="option"
              aria-selected={props.activeCitySlug === option.slug}
              class="city-picker-modal-option"
              classList={{
                'city-picker-modal-option--active': props.activeCitySlug === option.slug,
                'city-picker-modal-option--highlighted': highlightedIndex() === index() + 1,
              }}
              onClick={() => handleSelect(option.slug)}
              data-testid={`city-picker-modal-option-${option.slug}`}
            >
              <span>{option.city}</span>
              <span class="city-picker-modal-option-count">{option.count}</span>
            </li>
          )}
        </For>
      </ul>
    </ModalShell>
  );
}

export default CityPickerModal;
