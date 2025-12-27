/**
 * Filter chips component for button-group style selection.
 * Used for event types, date buckets, and similar categorical filters.
 * 
 * Features:
 * - Horizontal scrollable on mobile
 * - Toggle selection (click again to deselect)
 * - Visual feedback with accent colors
 */

import { For, Show, type JSX } from 'solid-js';

export interface FilterChip {
  value: string;
  label: string;
  icon?: () => JSX.Element;
}

interface FilterChipsProps {
  /** Label for the filter group */
  label?: string;
  /** Available options */
  options: FilterChip[];
  /** Currently selected value (null for none) */
  value: string | null;
  /** Callback when selection changes */
  onChange: (value: string | null) => void;
  /** Allow deselecting (clicking selected item clears it) */
  allowDeselect?: boolean;
}

function FilterChips(props: FilterChipsProps) {
  const handleClick = (chipValue: string) => {
    if (props.value === chipValue && props.allowDeselect !== false) {
      props.onChange(null);
    } else {
      props.onChange(chipValue);
    }
  };

  return (
    <div class="space-y-2">
      <Show when={props.label}>
        <label class="block text-xs font-medium text-fg-tertiary uppercase tracking-wider">
          {props.label}
        </label>
      </Show>
      
      <div class="flex flex-wrap gap-2">
        <For each={props.options}>
          {(chip) => (
            <button
              type="button"
              onClick={() => handleClick(chip.value)}
              class={`
                inline-flex items-center gap-1.5 px-3 py-1.5
                text-sm font-medium rounded-full
                border transition-all duration-200
                ${props.value === chip.value
                  ? 'bg-accent-primary/10 border-accent-primary text-accent-primary'
                  : 'bg-bg-secondary border-border text-fg-secondary hover:border-fg-tertiary hover:text-fg-primary'
                }
              `}
            >
              <Show when={chip.icon}>
                <span class="w-4 h-4">{chip.icon!()}</span>
              </Show>
              {chip.label}
            </button>
          )}
        </For>
      </div>
    </div>
  );
}

export default FilterChips;
