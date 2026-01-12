import { For, Show, createSignal, onMount, onCleanup } from 'solid-js';
import type { EventSummary } from '@/types/event';
import PosterCard from '@/components/PosterCard';
import PosterCardSkeleton from '@/components/PosterCardSkeleton';
import CarouselDots from './CarouselDots';

const SCROLL_DEBOUNCE_MS = 50;
const CARD_WIDTH_RATIO = 0.85;

interface PosterCarouselProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary) => void;
  onEventHover?: (event: EventSummary) => void;
}

/**
 * Calculates the active card index based on scroll position.
 */
export function calculateActiveIndex(
  scrollLeft: number,
  containerWidth: number,
  cardCount: number,
  gap: number
): number {
  if (cardCount === 0) return 0;
  const cardWidth = containerWidth * CARD_WIDTH_RATIO;
  const totalCardWidth = cardWidth + gap;
  const index = Math.round(scrollLeft / totalCardWidth);
  return Math.max(0, Math.min(index, cardCount - 1));
}

/**
 * Mobile-optimized horizontal carousel for poster cards.
 *
 * Uses CSS scroll-snap for smooth, native-feeling navigation.
 * Shows progress dots to indicate position within the carousel.
 */
function PosterCarousel(props: PosterCarouselProps) {
  const [activeIndex, setActiveIndex] = createSignal(0);
  let trackRef: HTMLDivElement | undefined;
  let scrollTimeout: ReturnType<typeof setTimeout> | undefined;

  const skeletonCount = () => props.skeletonCount ?? 4;
  const eventCount = () => props.events.length;

  const handleScroll = () => {
    if (scrollTimeout) clearTimeout(scrollTimeout);
    scrollTimeout = setTimeout(() => {
      if (!trackRef) return;
      const gap = parseFloat(getComputedStyle(trackRef).gap) || 16;
      const index = calculateActiveIndex(
        trackRef.scrollLeft,
        trackRef.clientWidth,
        eventCount(),
        gap
      );
      setActiveIndex(index);
    }, SCROLL_DEBOUNCE_MS);
  };

  const scrollToIndex = (index: number) => {
    if (!trackRef) return;
    const gap = parseFloat(getComputedStyle(trackRef).gap) || 16;
    const cardWidth = trackRef.clientWidth * CARD_WIDTH_RATIO;
    const scrollPosition = index * (cardWidth + gap);
    trackRef.scrollTo({ left: scrollPosition, behavior: 'smooth' });
  };

  onMount(() => {
    trackRef?.addEventListener('scroll', handleScroll, { passive: true });
  });

  onCleanup(() => {
    if (scrollTimeout) clearTimeout(scrollTimeout);
    trackRef?.removeEventListener('scroll', handleScroll);
  });

  return (
    <div class="poster-carousel">
      <div class="poster-carousel-track-wrapper">
        <div ref={trackRef} class="poster-carousel-track">
          <Show
            when={!props.loading}
            fallback={
              <For each={Array.from({ length: skeletonCount() })}>
                {() => (
                  <div class="poster-carousel-card">
                    <PosterCardSkeleton />
                  </div>
                )}
              </For>
            }
          >
            <For each={props.events}>
              {(event) => (
                <div class="poster-carousel-card">
                  <PosterCard
                    event={event}
                    onClick={props.onEventClick}
                    onHover={props.onEventHover}
                  />
                </div>
              )}
            </For>
          </Show>
        </div>
      </div>
      <Show when={!props.loading && eventCount() > 1}>
        <CarouselDots
          total={eventCount()}
          active={activeIndex()}
          onDotClick={scrollToIndex}
        />
      </Show>
    </div>
  );
}

export default PosterCarousel;
