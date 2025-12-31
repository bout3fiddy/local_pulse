import { createSignal, For, Show, createMemo } from 'solid-js';

interface FilterGroupProps {
  label: string;
  options: string[];
  selected: string;
  onSelect: (option: string) => void;
  variant: 'filled' | 'outlined';
  maxVisible?: number;
}

function FilterGroup(props: FilterGroupProps) {
  const [showAll, setShowAll] = createSignal(false);
  const maxVisible = () => props.maxVisible ?? 7;

  const visibleOptions = createMemo(() => {
    if (showAll()) return props.options;
    return props.options.slice(0, maxVisible());
  });

  const hiddenCount = createMemo(() => {
    const hidden = props.options.length - maxVisible();
    return hidden > 0 ? hidden : 0;
  });

  const getButtonClasses = (option: string) => {
    const isSelected = props.selected === option;
    const base = 'px-3 py-1.5 text-xs font-medium border-2 transition-all duration-200 uppercase tracking-wider';

    if (props.variant === 'filled') {
      return isSelected
        ? `${base} border-accent-green bg-accent-green text-bg-primary shadow-[0_0_12px_rgba(0,173,67,0.4)]`
        : `${base} border-border/60 bg-bg-tertiary/80 text-fg-secondary hover:border-accent-green hover:text-accent-green hover:bg-bg-tertiary`;
    }

    return isSelected
      ? `${base} border-accent-green bg-accent-green/10 text-accent-green shadow-[0_0_12px_rgba(0,173,67,0.3),inset_0_0_20px_rgba(0,173,67,0.1)]`
      : `${base} border-border/60 bg-bg-tertiary/80 text-fg-secondary hover:border-accent-green/50 hover:text-accent-green hover:bg-bg-tertiary`;
  };

  return (
    <div class="py-3">
      <div class="flex items-center gap-3 mb-3">
        <span class="text-accent-green text-xs font-bold tracking-widest">
          [{props.label}]
        </span>
        <div class="flex-1 h-px bg-gradient-to-r from-accent-green/30 to-transparent" />
      </div>

      <div class="flex flex-wrap gap-2 items-center">
        <For each={visibleOptions()}>
          {(option) => (
            <button
              type="button"
              onClick={() => props.onSelect(option)}
              class={getButtonClasses(option)}
            >
              {option}
            </button>
          )}
        </For>

        <Show when={hiddenCount() > 0}>
          <button
            type="button"
            onClick={() => setShowAll(!showAll())}
            class="px-3 py-1.5 text-xs font-medium border border-dashed border-border text-text-muted hover:border-accent-green/50 hover:text-accent-green transition-all duration-200 uppercase tracking-wider"
          >
            {showAll() ? '← less' : `+${hiddenCount()} more`}
          </button>
        </Show>
      </div>
    </div>
  );
}

interface FilterSectionProps {
  typeFilters: string[];
  cityFilters: string[];
  selectedType: string;
  selectedCity: string;
  onTypeSelect: (type: string) => void;
  onCitySelect: (city: string) => void;
}

export default function FilterSection(props: FilterSectionProps) {
  return (
    <div class="border border-border bg-bg-secondary/50 p-4">
      <FilterGroup
        label="TYPE"
        options={props.typeFilters}
        selected={props.selectedType}
        onSelect={props.onTypeSelect}
        variant="filled"
        maxVisible={8}
      />

      <div class="h-px bg-border my-1" />

      <FilterGroup
        label="CITY"
        options={props.cityFilters}
        selected={props.selectedCity}
        onSelect={props.onCitySelect}
        variant="outlined"
        maxVisible={7}
      />
    </div>
  );
}
