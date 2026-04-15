import type { Component } from 'solid-js';

const LandingHero: Component = () => {
  return (
    <section class="landing-hero hero-block">
      <div class="landing-hero-content">
        <h1 class="hero-title">Discover your city's pulse</h1>
        <p class="hero-subtitle">
          <span class="hero-subtitle-full">Sub-cultural events, workshops, communities and more</span>
          <span class="hero-subtitle-short">Sub-cultural events, workshops and more</span>
        </p>
      </div>
    </section>
  );
};

export default LandingHero;
