import { Show, createMemo, type JSX } from 'solid-js';
import FilterChipTrack, { type FilterChipTrackItem } from './FilterChipTrack';
import type { SearchTimeIntent } from '@/pages/landing/useLandingSearch';

export interface SearchIntentChipsProps {
  timeIntent: SearchTimeIntent | null;
  onTimeIntentChange: (intent: SearchTimeIntent | null) => void;
  city: string | null;
  cityOptions: string[];
  onCityChange: (city: string | null) => void;
  showTimeIntents?: boolean;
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

  const layoutDependency = createMemo(() =>
    [
      props.showTimeIntents === false ? 'no-time-intents' : 'time-intents',
      props.timeIntent ?? '__none-time__',
      props.city ?? '__none-city__',
      props.cityOptions.join('|'),
      props.disabled ? 'disabled' : 'enabled',
    ].join(':')
  );

  const items = createMemo<FilterChipTrackItem[]>(() => {
    const next: FilterChipTrackItem[] = [];

    if (props.showTimeIntents !== false) {
      next.push(
        {
          key: 'today',
          label: 'Today',
          active: props.timeIntent === 'today',
          onClick: () => toggleTime('today'),
          disabled: props.disabled,
        },
        {
          key: 'weekend',
          label: 'Weekends',
          active: props.timeIntent === 'weekend',
          onClick: () => toggleTime('weekend'),
          disabled: props.disabled,
        }
      );
    }

    for (const city of props.cityOptions) {
      next.push({
        key: `city:${city}`,
        label: city,
        active: props.city === city,
        onClick: () => toggleCity(city),
        disabled: props.disabled,
      });
    }

    return next;
  });

  return (
    <Show when={items().length > 0}>
      <div class="search-intent-row" aria-label="Quick filters">
        <span class="search-intent-label" aria-hidden="true">
          Quick filters
        </span>
        <FilterChipTrack
          items={items()}
          variant="search-intent"
          showIndicator
          layoutDependency={layoutDependency}
        />
      </div>
    </Show>
  );
}

export default SearchIntentChips;
