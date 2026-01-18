import { For } from 'solid-js';

interface RangeOption {
  label: string;
  value: number;
}

interface RangeSelectorProps {
  value: number;
  options: RangeOption[];
  onChange: (value: number) => void;
  label?: string;
}

export default function RangeSelector(props: RangeSelectorProps) {
  return (
    <div class="range-selector">
      {props.label && <span class="range-label">{props.label}</span>}
      <div class="range-options">
        <For each={props.options}>
          {(option) => (
            <button
              class={`range-pill ${option.value === props.value ? 'range-pill--active' : ''}`}
              type="button"
              onClick={() => props.onChange(option.value)}
            >
              {option.label}
            </button>
          )}
        </For>
      </div>
    </div>
  );
}
