import { For, type JSX } from 'solid-js';
import {
  buildCityPath,
  type CityContextOption,
} from '@/utils/cityContext';

interface CityContextChipsProps {
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (citySlug: string | null) => void;
}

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

  return (
    <section
      class="city-context-strip"
      aria-label="Browse by city"
    >
      <div class="city-context-strip-inner">
        <div class="city-context-row">
          <div class="city-context-track" data-testid="city-context-track">
            <a
              href={buildCityPath(null)}
              class="city-context-chip"
              classList={{ 'city-context-chip--active': !props.activeCitySlug }}
              onClick={(event) => handleSelect(event, null)}
              aria-current={!props.activeCitySlug ? 'page' : undefined}
            >
              All cities
            </a>
            <For each={props.options}>
              {(option) => (
                <a
                  href={buildCityPath(option.slug)}
                  class="city-context-chip"
                  classList={{ 'city-context-chip--active': props.activeCitySlug === option.slug }}
                  onClick={(event) => handleSelect(event, option.slug)}
                  aria-current={props.activeCitySlug === option.slug ? 'page' : undefined}
                >
                  <span>{option.city}</span>
                  <span class="city-context-chip-count">{option.count}</span>
                </a>
              )}
            </For>
          </div>
        </div>
      </div>
    </section>
  );
}

export default CityContextChips;
