import { Show, type Component, type JSX } from 'solid-js';
import { SearchIcon } from '@/components/icons';
import SearchInputField from '@/components/ui/SearchInputField';
import { SEARCH_PLACEHOLDER } from './searchConstants';

interface LandingHeroProps {
  query: string;
  onSearchInput: (value: string) => void;
  onSearchSubmit: () => void;
  onSearchClear: () => void;
  searchActive: boolean;
  submitDisabled: boolean;
  cityPicker?: JSX.Element;
}

const LandingHero: Component<LandingHeroProps> = (props) => {
  const handleSubmit = (e: Event) => {
    e.preventDefault();
    props.onSearchSubmit();
  };

  return (
    <section class="landing-hero hero-block">
      <div class="landing-hero-content">
        <h1 class="hero-title">Discover your city's pulse</h1>
        <p class="hero-subtitle">
          Browse hip sub-cultural events, workshops, communities and more ...
        </p>
        <form class="hero-search-row" onSubmit={handleSubmit}>
          <div class="hero-search-pill">
            <span class="hero-search-icon" aria-hidden="true">
              <SearchIcon />
            </span>
            <SearchInputField
              context="hero"
              value={props.query}
              class="hero-search-input"
              placeholder={SEARCH_PLACEHOLDER}
              onInput={props.onSearchInput}
              onSubmit={props.onSearchSubmit}
            />
            <Show when={props.query.length > 0}>
              <button
                type="button"
                class="hero-search-clear"
                onClick={(event) => {
                  event.preventDefault();
                  props.onSearchClear();
                }}
                aria-label="Clear search"
              >
                Clear
              </button>
            </Show>
          </div>
          <button
            type="submit"
            class="hero-btn-explore"
            disabled={props.submitDisabled}
          >
            {props.searchActive ? 'Search' : 'Explore'}
          </button>
        </form>
        <Show when={props.cityPicker}>
          <div class="hero-city-context">{props.cityPicker}</div>
        </Show>
      </div>
    </section>
  );
};

export default LandingHero;
