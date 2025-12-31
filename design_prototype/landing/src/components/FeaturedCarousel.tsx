import { For, onMount, onCleanup, createSignal } from 'solid-js';
import type { EventData } from '../data';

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
      <div class="flex items-center gap-3 mb-6">
        <span class="w-8 h-0.5 bg-accent"></span>
        <h2 class="text-sm font-bold uppercase tracking-widest text-accent">
          Featured Events
        </h2>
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
                class="flex-shrink-0 w-[400px] md:w-[500px] bg-bg-card rounded-[--radius-lg] overflow-hidden shadow-[--shadow-card] border border-border-subtle cursor-pointer hover:shadow-[--shadow-hover] hover:border-border transition-all duration-300 group"
                onClick={() => handleClick(event)}
              >
                <div class="relative aspect-[16/10] overflow-hidden">
                  <img
                    src={event.image}
                    alt={event.title}
                    class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                  />
                  <div class="absolute inset-0 bg-gradient-to-t from-bg-card/90 via-bg-card/20 to-transparent" />

                  <div class="absolute top-3 left-3 bg-accent text-white px-3 py-2 rounded-[--radius-sm] text-center shadow-lg">
                    <span class="block text-[10px] font-bold uppercase tracking-wide">
                      {event.month}
                    </span>
                    <span class="block text-xl font-bold leading-none">
                      {event.day}
                    </span>
                  </div>

                  <span class="absolute top-3 right-3 bg-white/10 backdrop-blur-sm text-white px-3 py-1 rounded-[--radius-sm] text-xs font-semibold uppercase tracking-wide border border-white/20">
                    {event.type}
                  </span>

                  <div class="absolute bottom-0 left-0 right-0 p-4">
                    <h3 class="font-bold text-lg text-white mb-1 leading-tight line-clamp-1">
                      {event.title}
                    </h3>
                    <p class="text-white/70 text-sm">
                      {event.venue} · {event.city}
                    </p>
                  </div>
                </div>

                <div class="p-4 flex items-center justify-between">
                  <div class="flex flex-wrap gap-1.5">
                    <For each={event.performers?.slice(0, 3) || []}>
                      {(performer) => (
                        <span class="bg-accent-soft text-accent px-2 py-1 rounded-[--radius-sm] text-xs font-medium">
                          {performer}
                        </span>
                      )}
                    </For>
                  </div>
                  <button
                    type="button"
                    class="text-accent text-sm font-semibold hover:text-accent-hover transition-colors"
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

        {/* Fade edges */}
        <div class="absolute inset-y-0 left-0 w-16 bg-gradient-to-r from-bg to-transparent pointer-events-none z-10" />
        <div class="absolute inset-y-0 right-0 w-16 bg-gradient-to-l from-bg to-transparent pointer-events-none z-10" />
      </div>
    </div>
  );
}
