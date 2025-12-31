import { For } from 'solid-js';

interface FilterPillsProps {
  options: string[];
  selected: string;
  onSelect: (option: string) => void;
}

export default function FilterPills(props: FilterPillsProps) {
  return (
    <div class="flex flex-wrap gap-2">
      <For each={props.options}>
        {(option) => (
          <button
            type="button"
            onClick={() => props.onSelect(option)}
            class={`px-4 py-2 rounded-[--radius-sm] text-sm font-medium border transition-all duration-200 ${
              props.selected === option
                ? 'border-accent bg-accent text-white shadow-[0_0_12px_rgba(232,93,4,0.3)]'
                : 'border-border bg-bg-card text-text-muted hover:border-accent hover:text-accent hover:bg-accent-soft'
            }`}
          >
            {option}
          </button>
        )}
      </For>
    </div>
  );
}
