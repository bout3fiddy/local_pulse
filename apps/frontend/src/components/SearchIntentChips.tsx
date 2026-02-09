import { For, Show, type JSX } from 'solid-js';

export type SearchTimeIntent = 'today' | 'weekend';

export interface SearchIntentChipsProps {
  timeIntent: SearchTimeIntent | null;
  onTimeIntentChange: (intent: SearchTimeIntent | null) => void;
  city: string | null;
  cityOptions: string[];
  onCityChange: (city: string | null) => void;
  disabled?: boolean;
}

function SearchIntentChips(props: SearchIntentChipsProps): JSX.Element {
  const toggleTime = (intent: SearchTimeIntent) => {
    if (props.disabled) return;
    props.onTimeIntentChange(props.timeIntent === intent ? null : intent);
  };

  const toggleCity = (city: string) => {
    if (props.disabled) return;
    props.onCityChange(props.city === city ? null : city);
  };

  return (
    <div class="search-intent-row" aria-label="Quick filters">
      <span class="search-intent-label" aria-hidden="true">
        Quick filters
      </span>
      <div class="search-intent-chips">
        <button
          type="button"
          class="search-intent-chip"
          classList={{ 'search-intent-chip--active': props.timeIntent === 'today' }}
          onClick={() => toggleTime('today')}
          disabled={props.disabled}
        >
          Today
        </button>
        <button
          type="button"
          class="search-intent-chip"
          classList={{ 'search-intent-chip--active': props.timeIntent === 'weekend' }}
          onClick={() => toggleTime('weekend')}
          disabled={props.disabled}
        >
          Weekend
        </button>
        <Show when={props.cityOptions.length > 0}>
          <span class="search-intent-divider" aria-hidden="true" />
          <For each={props.cityOptions}>
            {(city) => (
              <button
                type="button"
                class="search-intent-chip"
                classList={{ 'search-intent-chip--active': props.city === city }}
                onClick={() => toggleCity(city)}
                disabled={props.disabled}
              >
                {city}
              </button>
            )}
          </For>
        </Show>
      </div>
    </div>
  );
}

export default SearchIntentChips;
