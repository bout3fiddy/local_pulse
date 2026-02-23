import { For, Show, createSignal, createEffect, onMount, onCleanup } from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterCard from '@/components/PosterCard';
import PosterCardSkeleton from '@/components/PosterCardSkeleton';
import CarouselDots from './CarouselDots';

interface PosterCarouselProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

type ScrollProgress = {
  progress: number;
  activeIndex: number;
};

/**
 * Derives fractional progress and active index from native scroll metrics.
 * This intentionally avoids duplicating CSS card width logic in JS.
 */
export function calculateScrollProgress(
  scrollLeft: number,
  scrollWidth: number,
  clientWidth: number,
  cardCount: number
): ScrollProgress {
  const clampedCount = Math.max(0, cardCount);
  if (clampedCount <= 1) {
    return { progress: 0, activeIndex: 0 };
  }

  const maxIndex = clampedCount - 1;
  const maxScrollable = Math.max(0, scrollWidth - clientWidth);
  if (maxScrollable <= 0) {
    return { progress: 0, activeIndex: 0 };
  }

  const normalizedScroll = Math.max(0, Math.min(scrollLeft, maxScrollable));
  const rawProgress = (normalizedScroll / maxScrollable) * maxIndex;
  const progress = Math.max(0, Math.min(rawProgress, maxIndex));
  const activeIndex = Math.max(0, Math.min(Math.round(progress), maxIndex));
  return { progress, activeIndex };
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
    const { progress, activeIndex } = calculateScrollProgress(
      trackRef.scrollLeft,
      trackRef.scrollWidth,
      trackRef.clientWidth,
      count
    );
    setScrollProgress(progress);
    setActiveIndex(activeIndex);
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
    const count = eventCount();
    const maxIndex = Math.max(0, count - 1);
    const clampedIndex = Math.max(0, Math.min(index, maxIndex));
    setActiveIndex(clampedIndex);
    setScrollProgress(clampedIndex);

    const targetCard = trackRef.querySelectorAll<HTMLElement>('.poster-carousel-card')[clampedIndex];
    if (targetCard) {
      targetCard.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
      return;
    }

    const maxScrollable = Math.max(0, trackRef.scrollWidth - trackRef.clientWidth);
    const fallbackLeft =
      maxIndex <= 0 ? 0 : (clampedIndex / maxIndex) * maxScrollable;
    trackRef.scrollTo({ left: fallbackLeft, behavior: 'smooth' });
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
