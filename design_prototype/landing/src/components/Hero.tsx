interface HeroProps {
  onExplore: () => void;
  onPublish: () => void;
}

export default function Hero(props: HeroProps) {
  return (
    <section class="relative min-h-[50vh] flex flex-col items-center justify-center text-center px-6 py-12 bg-bg overflow-hidden">
      {/* Poster wall background with blur and darkening */}
      <div
        class="absolute inset-0 scale-105"
        style={{
          "background-image": "url('/images/poster-wall.jpg')",
          "background-size": "cover",
          "background-position": "center",
          "filter": "blur(3px) brightness(0.35) saturate(0.8)",
        }}
      />
      {/* Orange glow overlays */}
      <div class="absolute inset-0 bg-[radial-gradient(ellipse_80%_50%_at_50%_-20%,rgba(232,93,4,0.2),transparent)]" />
      <div class="absolute inset-0 bg-[radial-gradient(circle_at_80%_80%,rgba(232,93,4,0.1),transparent)]" />
      {/* Bottom fade to blend into content */}
      <div class="absolute bottom-0 left-0 right-0 h-32 bg-gradient-to-t from-bg via-bg/80 to-transparent" />

      <div class="relative z-10 max-w-[700px]">
        <h1 class="font-display text-4xl sm:text-5xl lg:text-6xl font-bold tracking-wider mb-3 text-text-light">
          Local <span class="text-accent">Pulse</span>
        </h1>

        <p class="text-base sm:text-lg text-text-muted max-w-[450px] mx-auto mb-8 leading-relaxed tracking-wide">
          Discover underground events, hidden venues, and the pulse of your city's creative scene.
        </p>

        <div class="flex flex-col sm:flex-row gap-3 justify-center">
          <button
            type="button"
            onClick={props.onExplore}
            class="px-6 py-3 bg-accent text-white font-semibold rounded-[--radius-md] shadow-[--shadow-glow] hover:bg-accent-hover hover:-translate-y-0.5 hover:shadow-[0_0_50px_rgba(232,93,4,0.25)] transition-all duration-200 active:translate-y-0 active:shadow-none"
          >
            Explore Events
          </button>
          <button
            type="button"
            onClick={props.onPublish}
            class="px-6 py-3 bg-transparent text-text border border-border rounded-[--radius-md] font-semibold hover:border-accent hover:text-accent transition-all duration-200"
          >
            Publish Your Event
          </button>
        </div>
      </div>
    </section>
  );
}
