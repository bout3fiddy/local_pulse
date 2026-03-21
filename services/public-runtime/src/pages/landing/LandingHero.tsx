import { Show, type Component } from 'solid-js';
import { SearchIcon, XIcon } from '@/components/icons';
import SearchInputField from '@/components/ui/SearchInputField';
import { useMobile } from '@/hooks/useMobile';
import { SEARCH_PLACEHOLDER, SEARCH_PLACEHOLDER_MOBILE } from './searchConstants';

interface LandingHeroProps {
  query: string;
  onSearchInput: (value: string) => void;
  onSearchSubmit: () => void;
  onSearchClear: () => void;
  searchActive: boolean;
  submitDisabled: boolean;
}

const LandingHero: Component<LandingHeroProps> = (props) => {
  const isMobile = useMobile();
  const placeholder = () => isMobile() ? SEARCH_PLACEHOLDER_MOBILE : SEARCH_PLACEHOLDER;

  const handleSubmit = (e: Event) => {
    e.preventDefault();
    props.onSearchSubmit();
  };

  return (
    <section class="landing-hero hero-block">
      <div class="landing-hero-content">
        <h1 class="hero-title">Discover your city's pulse</h1>
        <p class="hero-subtitle">
          <span class="hero-subtitle-full">Sub-cultural events, workshops, communities and more</span>
          <span class="hero-subtitle-short">Sub-cultural events, workshops and more</span>
        </p>
        <form class="hero-search-row" onSubmit={handleSubmit}>
          <div class="hero-search-pill">
            <Show
              when={props.query.length > 0}
              fallback={
                <span class="hero-search-icon" aria-hidden="true">
                  <SearchIcon />
                </span>
              }
            >
              <button
                type="button"
                class="hero-search-icon"
                onClick={(event) => {
                  event.preventDefault();
                  props.onSearchClear();
                }}
                aria-label="Clear search"
              >
                <XIcon />
              </button>
            </Show>
            <SearchInputField
              context="hero"
              value={props.query}
              class="hero-search-input"
              placeholder={placeholder()}
              onInput={props.onSearchInput}
              onSubmit={props.onSearchSubmit}
            />
            <button
              type="submit"
              class="hero-btn-explore"
              disabled={props.submitDisabled}
            >
              {props.searchActive && props.query.length > 0 ? 'Search' : 'Explore'}
            </button>
          </div>
        </form>
      </div>
    </section>
  );
};

export default LandingHero;
