import { createSignal, type Component } from 'solid-js';

interface LandingHeroProps {
  onExplore: (query: string) => void;
  onPublish: () => void;
}

const SearchIcon = () => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    fill="none"
    viewBox="0 0 24 24"
    stroke-width={1.5}
    stroke="currentColor"
  >
    <path
      stroke-linecap="round"
      stroke-linejoin="round"
      d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z"
    />
  </svg>
);

const LandingHero: Component<LandingHeroProps> = (props) => {
  const [query, setQuery] = createSignal('');

  const handleSubmit = (e: Event) => {
    e.preventDefault();
    props.onExplore(query());
  };

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      props.onExplore(query());
    }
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
            <input
              type="search"
              class="hero-search-input"
              placeholder="Search by vibe, venue, or neighborhood"
              value={query()}
              onInput={(e) => setQuery(e.currentTarget.value)}
              onKeyDown={handleKeyDown}
              aria-label="Search events"
            />
          </div>
          <button type="submit" class="hero-btn-explore">
            Explore
          </button>
          <button
            type="button"
            class="hero-btn-publish"
            onClick={props.onPublish}
          >
            Publish
          </button>
        </form>
      </div>
    </section>
  );
};

export default LandingHero;
