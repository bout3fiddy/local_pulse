import { For, Show, createSignal, createEffect, onMount, onCleanup } from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterCard from '@/components/PosterCard';
import PosterCardSkeleton from '@/components/PosterCardSkeleton';
import CarouselDots from './CarouselDots';

const CARD_WIDTH_RATIO = 0.85;
const CARD_MAX_WIDTH = 400;

interface PosterCarouselProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

/**
 * Calculates the effective card width matching CSS: 85vw capped at 400px.
 * Uses viewport width (not container) to match CSS `85vw` unit.
 */
export function getEffectiveCardWidth(): number {
  if (typeof window === 'undefined') return CARD_MAX_WIDTH;
  const rawWidth = window.innerWidth * CARD_WIDTH_RATIO;
  return Math.min(rawWidth, CARD_MAX_WIDTH);
}

/**
 * Calculates the active card index based on scroll position.
 */
export function calculateActiveIndex(
  scrollLeft: number,
  cardCount: number,
  gap: number
): number {
  if (cardCount === 0) return 0;
  const cardWidth = getEffectiveCardWidth();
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
  const [scrollProgress, setScrollProgress] = createSignal(0);
  let trackRef: HTMLDivElement | undefined;
  let scrollFrame: number | undefined;

  const skeletonCount = () => props.skeletonCount ?? 4;
  const eventCount = () => props.events.length;

  // Clamp activeIndex when events list shrinks (e.g., after filtering)
  createEffect(() => {
    const count = eventCount();
    if (count > 0 && activeIndex() >= count) {
      setActiveIndex(count - 1);
    }
  });

  const updateScrollState = () => {
    if (!trackRef) return;
    const count = eventCount();
    const gap = parseFloat(getComputedStyle(trackRef).gap) || 16;
    const cardWidth = getEffectiveCardWidth();
    const totalCardWidth = cardWidth + gap;

    const rawProgress = totalCardWidth > 0 ? trackRef.scrollLeft / totalCardWidth : 0;
    const maxProgress = Math.max(0, count - 1);
    setScrollProgress(Math.max(0, Math.min(rawProgress, maxProgress)));

    const index = calculateActiveIndex(trackRef.scrollLeft, count, gap);
    setActiveIndex(index);
  };

  const handleScroll = () => {
    if (scrollFrame !== undefined) return;
    scrollFrame = requestAnimationFrame(() => {
      scrollFrame = undefined;
      updateScrollState();
    });
  };

  const scrollToIndex = (index: number) => {
    if (!trackRef) return;
    const gap = parseFloat(getComputedStyle(trackRef).gap) || 16;
    const cardWidth = getEffectiveCardWidth();
    const scrollPosition = index * (cardWidth + gap);
    setActiveIndex(index);
    setScrollProgress(index);
    trackRef.scrollTo({ left: scrollPosition, behavior: 'smooth' });
  };

  onMount(() => {
    updateScrollState();
    trackRef?.addEventListener('scroll', handleScroll, { passive: true });
  });

  onCleanup(() => {
    if (scrollFrame !== undefined) cancelAnimationFrame(scrollFrame);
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
                    hidden={props.activePosterId === event.poster_id}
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
          progress={scrollProgress()}
          onDotClick={scrollToIndex}
        />
      </Show>
    </div>
  );
}

export default PosterCarousel;
