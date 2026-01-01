import type { Component } from 'solid-js';

interface LandingHeroProps {
  onExplore: () => void;
  onPublish: () => void;
}

const LandingHero: Component<LandingHeroProps> = (props) => (
  <section class="landing-hero">
    <div class="hero-bg" />
    <div class="landing-hero-content">
      <h1 class="hero-title">LOCAL PULSE</h1>
      <p class="font-mono text-fg-primary mb-10 leading-relaxed text-base sm:text-lg max-w-[600px]">
        Discover underground events, hidden venues, and the pulse of your city's creative scene.
      </p>
      <div class="landing-hero-actions">
        <button
          type="button"
          onClick={props.onExplore}
          class="hero-cta hero-cta-primary"
        >
          Explore Events
        </button>
        <button
          type="button"
          onClick={props.onPublish}
          class="hero-cta hero-cta-secondary"
        >
          Publish Your Event
        </button>
      </div>
    </div>
  </section>
);

export default LandingHero;
