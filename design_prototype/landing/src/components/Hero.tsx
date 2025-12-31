import PosterHistory from './PosterHistory';
import TypeWriter from './TypeWriter';

interface HeroProps {
  onExplore: () => void;
  onPublish: () => void;
}

export default function Hero(props: HeroProps) {
  return (
    <section class="relative min-h-[85vh] flex items-center bg-bg overflow-hidden crt-scanlines">
      <div
        class="absolute inset-0 scale-105"
        style={{
          "background-image": "url('/images/poster-wall.jpg')",
          "background-size": "cover",
          "background-position": "center",
          "filter": "blur(4px) brightness(0.25) saturate(0.7)",
        }}
      />
      <div
        class="absolute inset-0"
        style={{
          "background": "linear-gradient(135deg, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.6) 50%, rgba(0,0,0,0.75) 100%)"
        }}
      />
      <div class="absolute inset-0 bg-accent/3" />

      <div class="relative z-10 w-full max-w-7xl mx-auto px-6 lg:px-8 py-16">
        <div class="grid lg:grid-cols-2 gap-12 lg:gap-16 items-center">
          <div class="flex flex-col">
            <div
              class="flex items-center gap-2 text-accent font-mono text-xs tracking-widest mb-6"
              style={{ "text-shadow": "0 0 10px var(--color-accent-green), 0 2px 4px rgba(0,0,0,0.8)" }}
            >
              <span class="inline-block w-2 h-2 bg-accent animate-pulse" style={{ "box-shadow": "0 0 8px var(--color-accent-green)" }} />
              <span>SYSTEM_ONLINE</span>
              <span class="opacity-50">·</span>
              <span class="opacity-70">v2.0</span>
            </div>

            <h1
              class="font-display text-4xl sm:text-5xl lg:text-6xl xl:text-7xl font-bold tracking-wider mb-6 text-text-light"
              style={{ "text-shadow": "0 2px 8px rgba(0,0,0,0.8), 0 4px 16px rgba(0,0,0,0.5)" }}
            >
              local<span class="text-accent text-glow">Pulse</span>
            </h1>

            <p
              class="text-base sm:text-lg lg:text-xl text-text-secondary max-w-[500px] mb-8 leading-relaxed font-mono"
              style={{ "text-shadow": "0 1px 4px rgba(0,0,0,0.9), 0 2px 8px rgba(0,0,0,0.6)" }}
            >
              <TypeWriter
                text="Discover underground events, hidden venues, and the pulse of your city's creative scene."
                speed={25}
                delay={800}
              />
            </p>

            <div class="flex flex-col sm:flex-row gap-4 mb-8">
              <button
                type="button"
                onClick={props.onExplore}
                class="btn-glow px-8 py-4 bg-accent text-white font-bold border-2 border-black text-sm uppercase tracking-wider hover:bg-accent-hover transition-all duration-200 active:translate-y-1"
              >
                Explore Events
              </button>
              <button
                type="button"
                onClick={props.onPublish}
                class="px-8 py-4 bg-transparent text-text border-2 border-border font-semibold text-sm uppercase tracking-wider hover:border-accent hover:text-accent transition-all duration-200"
                style={{ "box-shadow": "var(--shadow-brutal)" }}
              >
                Publish Your Event
              </button>
            </div>

            <div class="flex items-center gap-6 text-xs font-mono text-text-muted">
              <div class="flex items-center gap-2">
                <span class="text-accent">◆</span>
                <span>500+ Events</span>
              </div>
              <div class="flex items-center gap-2">
                <span class="text-accent">◆</span>
                <span>12 Cities</span>
              </div>
              <div class="flex items-center gap-2">
                <span class="text-accent">◆</span>
                <span>100% Curated</span>
              </div>
            </div>
          </div>

          <div class="hidden lg:flex justify-end">
            <PosterHistory />
          </div>
        </div>
      </div>
    </section>
  );
}
