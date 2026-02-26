import { createMemo, type JSX } from 'solid-js';
import FilterChipTrack, { type FilterChipTrackItem } from './FilterChipTrack';
import {
  buildCityPath,
  type CityContextOption,
} from '@/utils/cityContext';

interface CityContextChipsProps {
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (citySlug: string | null) => void;
  inHero?: boolean;
}

const ALL_CITIES_KEY = '__all-cities__';

function isPrimaryNavigationClick(event: MouseEvent): boolean {
  return (
    event.button === 0 &&
    !event.defaultPrevented &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.altKey &&
    !event.shiftKey
  );
}

function CityContextChips(props: CityContextChipsProps): JSX.Element {
  const handleSelect = (event: MouseEvent, citySlug: string | null) => {
    if (!isPrimaryNavigationClick(event)) return;
    event.preventDefault();
    props.onSelectCity(citySlug);
  };

  const items = createMemo<FilterChipTrackItem[]>(() => [
    {
      key: ALL_CITIES_KEY,
      label: 'All cities',
      href: buildCityPath(null),
      active: !props.activeCitySlug,
      onClick: (event) => handleSelect(event, null),
      ariaCurrent: !props.activeCitySlug ? ('page' as const) : undefined,
    },
    ...props.options.map((option) => ({
      key: option.slug,
      label: (
        <>
          <span>{option.city}</span>
          <span class="city-context-chip-count">{option.count}</span>
        </>
      ),
      href: buildCityPath(option.slug),
      active: props.activeCitySlug === option.slug,
      onClick: (event: MouseEvent) => handleSelect(event, option.slug),
      ariaCurrent: props.activeCitySlug === option.slug ? ('page' as const) : undefined,
    })),
  ]);

  const layoutDependency = createMemo(() =>
    props.options.map((option) => `${option.slug}:${option.count}`).join('|')
  );

  return (
    <section
      class="city-context-strip"
      classList={{ 'city-context-strip--hero': props.inHero }}
      aria-label="Browse by city"
    >
      <div
        class="city-context-strip-inner"
        classList={{ 'city-context-strip-inner--hero': props.inHero }}
      >
        <div class="city-context-row">
          <FilterChipTrack
            items={items()}
            variant="city-context"
            showIndicator
            trackTestId="city-context-track"
            layoutDependency={layoutDependency}
          />
        </div>
      </div>
    </section>
  );
}

export default CityContextChips;
