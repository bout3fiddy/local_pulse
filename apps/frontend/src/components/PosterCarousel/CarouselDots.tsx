import { For, createMemo, createSignal, createEffect, onMount } from 'solid-js';

const MAX_VISIBLE_DOTS = 7;
const WINDOW_SIZE = 5;
const ACTIVE_DOT_WIDTH = 24;
const PROGRESS_EPSILON = 0.02;

interface CarouselDotsProps {
  total: number;
  active: number;
  /** Optional fractional index (0..total-1) for perfectly synced indicator movement while scrolling. */
  progress?: number;
  onDotClick?: (index: number) => void;
}

interface DotInfo {
  index: number;
  scale: 'full' | 'medium' | 'small';
}

interface IndicatorPosition {
  left: number;
  width: number;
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
 * Indicator follows scroll progress (when provided) to stay in sync with touch scrolling.
 */
function CarouselDots(props: CarouselDotsProps) {
  let containerRef: HTMLDivElement | undefined;

  const [indicatorPos, setIndicatorPos] = createSignal<IndicatorPosition>({ left: 0, width: ACTIVE_DOT_WIDTH });
  // Dots that should be transparent so the pill indicator is visible (active + neighbor during scroll).
  const [hiddenDots, setHiddenDots] = createSignal<Set<number>>(new Set([0]));

  const visibleDots = createMemo(() => calculateVisibleDots(props.total, props.active));
  const progress = createMemo(() => {
    const raw = props.progress ?? props.active;
    if (props.total <= 1) return 0;
    return Math.max(0, Math.min(raw, props.total - 1));
  });

  const getDotCenter = (index: number): number | null => {
    if (!containerRef) return null;
    const dot = containerRef.querySelector<HTMLButtonElement>(
      `button[data-carousel-dot=\"${index}\"]`
    );
    if (!dot) return null;
    return dot.offsetLeft + dot.offsetWidth / 2;
  };

  const updateIndicator = () => {
    const current = progress();
    const rounded = Math.round(current);

    let leftIndex = Math.floor(current);
    let rightIndex = Math.ceil(current);
    let t = current - leftIndex;

    // scroll-snap can land on a small, non-zero offset; treat near-integer progress as snapped.
    if (Math.abs(current - rounded) <= PROGRESS_EPSILON) {
      leftIndex = rounded;
      rightIndex = rounded;
      t = 0;
    }

    const leftCenter = getDotCenter(leftIndex);
    if (leftCenter === null) return;
    const rightCenter = getDotCenter(rightIndex) ?? leftCenter;
    const center = leftCenter + (rightCenter - leftCenter) * t;

    setHiddenDots(new Set([leftIndex, rightIndex]));
    setIndicatorPos({ left: center - ACTIVE_DOT_WIDTH / 2, width: ACTIVE_DOT_WIDTH });
  };

  onMount(() => {
    // Ensure we position after refs have been registered.
    requestAnimationFrame(updateIndicator);
  });

  createEffect(() => {
    progress();
    visibleDots();
    updateIndicator();
  });

  return (
    <div
      ref={containerRef}
      class="carousel-dots"
      role="tablist"
      aria-label="Carousel navigation"
    >
      {/* Sliding pill indicator */}
      <div
        class="carousel-dots-indicator"
        style={{
          transform: `translateX(${indicatorPos().left}px) translateY(-50%)`,
          width: `${indicatorPos().width}px`,
        }}
      />

      <For each={visibleDots()}>
        {(dot) => (
          <button
            type="button"
            class="carousel-dot"
            classList={{
              'carousel-dot--active': hiddenDots().has(dot.index),
              'carousel-dot--medium': dot.scale === 'medium',
              'carousel-dot--small': dot.scale === 'small',
            }}
            role="tab"
            aria-selected={dot.index === props.active}
            aria-label={`Go to item ${dot.index + 1}`}
            data-carousel-dot={dot.index}
            onClick={() => props.onDotClick?.(dot.index)}
          />
        )}
      </For>
    </div>
  );
}

export default CarouselDots;
