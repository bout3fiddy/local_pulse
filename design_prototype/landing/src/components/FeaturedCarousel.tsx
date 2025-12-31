import { For, onMount, onCleanup, createSignal } from 'solid-js';
import type { EventData } from '../data';
import { handleImageError } from '../utils/imageFallback';

interface FeaturedCarouselProps {
  events: EventData[];
  onClick?: (event: EventData) => void;
}

export default function FeaturedCarousel(props: FeaturedCarouselProps) {
  let containerRef: HTMLDivElement | undefined;
  let scrollRef: HTMLDivElement | undefined;
  const [isPaused, setIsPaused] = createSignal(false);

  onMount(() => {
    if (!scrollRef) return;

    let animationId: number;
    let scrollPosition = 0;
    const scrollSpeed = 0.5; // pixels per frame

    const animate = () => {
      if (!scrollRef || isPaused()) {
        animationId = requestAnimationFrame(animate);
        return;
      }

      scrollPosition += scrollSpeed;

      // Get the width of one set of items (half the total since we duplicate)
      const singleSetWidth = scrollRef.scrollWidth / 2;

      // Reset position when we've scrolled through one complete set
      if (scrollPosition >= singleSetWidth) {
        scrollPosition = 0;
      }

      scrollRef.style.transform = `translateX(-${scrollPosition}px)`;
      animationId = requestAnimationFrame(animate);
    };

    animationId = requestAnimationFrame(animate);

    onCleanup(() => {
      cancelAnimationFrame(animationId);
    });
  });

  const handleClick = (event: EventData) => {
    props.onClick?.(event);
  };

  // Duplicate events for seamless infinite scroll
  const duplicatedEvents = () => [...props.events, ...props.events];

  return (
    <div class="w-full overflow-hidden">
      <div class="mb-8">
        <h2 class="section-header mb-3">
          Featured Events
        </h2>
        <p class="font-mono text-text-muted text-sm pl-4">
          Curated picks from the underground
        </p>
      </div>

      <div
        ref={containerRef}
        class="relative"
        onMouseEnter={() => setIsPaused(true)}
        onMouseLeave={() => setIsPaused(false)}
      >
        <div
          ref={scrollRef}
          class="flex gap-6"
          style="will-change: transform;"
        >
          <For each={duplicatedEvents()}>
            {(event) => (
              <article
                class="flex-shrink-0 w-[380px] md:w-[460px] min-h-[360px] bg-bg-secondary overflow-hidden border-2 border-border cursor-pointer transition-all duration-300 group flex flex-col shadow-[4px_4px_0_0_#000] hover:shadow-[6px_6px_0_0_#000] hover:border-accent hover:-translate-y-1"
                onClick={() => handleClick(event)}
              >
                <div class="relative aspect-[16/10] overflow-hidden flex-shrink-0">
                  <img
                    src={event.image}
                    alt={event.title}
                    class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                    onError={handleImageError}
                    loading="lazy"
                  />
                  <div class="absolute inset-0 bg-gradient-to-t from-bg-primary/90 via-bg-primary/30 to-transparent" />

                  <div class="absolute top-3 left-3 date-badge">
                    <span class="date-badge-month">
                      {event.month}
                    </span>
                    <span class="date-badge-day">
                      {event.day}
                    </span>
                  </div>

                  <span class="absolute top-3 right-3 tag">
                    {event.type}
                  </span>

                  <div class="absolute bottom-0 left-0 right-0 p-4">
                    <h3 class="font-bold text-lg text-white mb-1 leading-tight line-clamp-2" style={{ "text-shadow": "0 2px 4px rgba(0,0,0,0.8)" }}>
                      {event.title}
                    </h3>
                    <p class="text-white/80 text-sm line-clamp-1 font-mono">
                      {event.venue} · {event.city}
                    </p>
                  </div>
                </div>

                <div class="p-4 flex items-center justify-between mt-auto min-h-[56px] border-t border-border">
                  <div class="flex gap-1.5 overflow-hidden h-[28px] flex-1 mr-3">
                    <For each={event.performers?.slice(0, 3) || []}>
                      {(performer) => (
                        <span class="bg-accent/10 text-accent px-2.5 py-1 text-xs font-medium whitespace-nowrap truncate max-w-[100px] border border-accent/30">
                          {performer}
                        </span>
                      )}
                    </For>
                  </div>
                  <button
                    type="button"
                    class="text-accent text-xs font-bold uppercase tracking-wider hover:text-accent-hover transition-colors flex-shrink-0"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleClick(event);
                    }}
                  >
                    View →
                  </button>
                </div>
              </article>
            )}
          </For>
        </div>

        <div class="absolute inset-y-0 left-0 w-8 bg-bg pointer-events-none z-10 opacity-80" />
        <div class="absolute inset-y-0 right-0 w-8 bg-bg pointer-events-none z-10 opacity-80" />
      </div>
    </div>
  );
}
