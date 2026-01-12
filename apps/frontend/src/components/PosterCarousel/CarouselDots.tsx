import { For, createMemo } from 'solid-js';

const MAX_VISIBLE_DOTS = 7;
const WINDOW_SIZE = 5;

interface CarouselDotsProps {
  total: number;
  active: number;
  onDotClick?: (index: number) => void;
}

interface DotInfo {
  index: number;
  scale: 'full' | 'medium' | 'small';
}

/**
 * Calculates which dots to show and their sizes for a sliding window effect.
 * When there are many items, shows a subset of dots that "slides" with the active position.
 */
export function calculateVisibleDots(total: number, active: number): DotInfo[] {
  if (total <= MAX_VISIBLE_DOTS) {
    return Array.from({ length: total }, (_, i) => ({
      index: i,
      scale: 'full' as const,
    }));
  }

  const halfWindow = Math.floor(WINDOW_SIZE / 2);
  let start = Math.max(0, active - halfWindow);
  let end = Math.min(total - 1, active + halfWindow);

  if (active < halfWindow) {
    end = WINDOW_SIZE - 1;
  } else if (active > total - 1 - halfWindow) {
    start = total - WINDOW_SIZE;
  }

  const dots: DotInfo[] = [];

  if (start > 0) {
    dots.push({ index: 0, scale: 'small' });
    if (start > 1) {
      for (let i = 1; i < start - 1; i++) {
        dots.push({ index: i, scale: 'small' });
      }
      dots.push({ index: start - 1, scale: 'medium' });
    }
  }

  for (let i = start; i <= end; i++) {
    dots.push({ index: i, scale: 'full' });
  }

  if (end < total - 1) {
    // Add medium transition dot adjacent to window
    dots.push({ index: end + 1, scale: 'medium' });

    // Add all remaining indices as small dots (ensures no indices are skipped)
    for (let i = end + 2; i < total; i++) {
      dots.push({ index: i, scale: 'small' });
    }
  }

  return dots;
}

/**
 * Progress indicator dots for carousel navigation.
 *
 * Supports clicking dots to navigate directly to that position.
 * Uses a sliding window effect when there are many items.
 */
function CarouselDots(props: CarouselDotsProps) {
  const visibleDots = createMemo(() => calculateVisibleDots(props.total, props.active));

  return (
    <div class="carousel-dots" role="tablist" aria-label="Carousel navigation">
      <For each={visibleDots()}>
        {(dot) => (
          <button
            type="button"
            class="carousel-dot"
            classList={{
              'carousel-dot--active': dot.index === props.active,
              'carousel-dot--medium': dot.scale === 'medium',
              'carousel-dot--small': dot.scale === 'small',
            }}
            role="tab"
            aria-selected={dot.index === props.active}
            aria-label={`Go to item ${dot.index + 1}`}
            onClick={() => props.onDotClick?.(dot.index)}
          />
        )}
      </For>
    </div>
  );
}

export default CarouselDots;
