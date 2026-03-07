import { Show, createSignal, type Component, type JSX } from 'solid-js';
import { SearchIcon } from '@/components/icons';
import SearchInputField from '@/components/ui/SearchInputField';
import { SEARCH_PLACEHOLDER } from './searchConstants';

interface LandingHeroProps {
  onExplore: (query: string) => void;
  cityContextChips?: JSX.Element;
}

const LandingHero: Component<LandingHeroProps> = (props) => {
  const [query, setQuery] = createSignal('');

  const handleSubmit = (e: Event) => {
    e.preventDefault();
    props.onExplore(query());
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
              value={query()}
              class="hero-search-input"
              placeholder={SEARCH_PLACEHOLDER}
              onInput={setQuery}
              onSubmit={() => props.onExplore(query())}
            />
          </div>
          <button type="submit" class="hero-btn-explore">
            Explore
          </button>
        </form>
        <Show when={props.cityContextChips}>
          <div class="hero-city-context">{props.cityContextChips}</div>
        </Show>
      </div>
    </section>
  );
};

export default LandingHero;
