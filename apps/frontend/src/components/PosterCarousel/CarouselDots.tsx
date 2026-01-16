import { For, createMemo, createSignal, createEffect, onMount, onCleanup } from 'solid-js';

const MAX_VISIBLE_DOTS = 7;
const WINDOW_SIZE = 5;
const ACTIVE_DOT_WIDTH = 24;

interface CarouselDotsProps {
  total: number;
  active: number;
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
 * Features a spring-animated sliding indicator for smooth transitions.
 */
const TRANSITION_DURATION = 280; // Match CSS transition duration

function CarouselDots(props: CarouselDotsProps) {
  let containerRef: HTMLDivElement | undefined;
  const dotRefs = new Map<number, HTMLButtonElement>();

  const [indicatorPos, setIndicatorPos] = createSignal<IndicatorPosition>({ left: 0, width: ACTIVE_DOT_WIDTH });
  const [isReady, setIsReady] = createSignal(false);
  // Track previous active to keep both dots hidden during transition
  const [hiddenDots, setHiddenDots] = createSignal<Set<number>>(new Set([0]));

  const visibleDots = createMemo(() => calculateVisibleDots(props.total, props.active));

  const updateIndicator = () => {
    const activeDot = dotRefs.get(props.active);
    if (!activeDot || !containerRef) return;

    const containerRect = containerRef.getBoundingClientRect();
    const dotRect = activeDot.getBoundingClientRect();

    // Center the pill indicator on the dot
    const dotCenter = dotRect.left + dotRect.width / 2 - containerRect.left;
    const indicatorLeft = dotCenter - ACTIVE_DOT_WIDTH / 2;

    setIndicatorPos({
      left: indicatorLeft,
      width: ACTIVE_DOT_WIDTH,
    });
  };

  onMount(() => {
    // Initial position without animation
    updateIndicator();
    // Enable animations after first render
    requestAnimationFrame(() => setIsReady(true));
  });

  let prevActive = props.active;
  let transitionTimeout: ReturnType<typeof setTimeout> | undefined;

  createEffect(() => {
    const newActive = props.active;
    visibleDots();

    if (prevActive !== newActive) {
      // Clear any pending transition
      if (transitionTimeout) clearTimeout(transitionTimeout);

      // Hide both old and new dots during transition
      setHiddenDots(new Set([prevActive, newActive]));

      // After transition, only keep new active hidden
      transitionTimeout = setTimeout(() => {
        setHiddenDots(new Set([newActive]));
      }, TRANSITION_DURATION);

      prevActive = newActive;
    }

    // Small delay to let DOM update with new dot positions
    requestAnimationFrame(updateIndicator);
  });

  onCleanup(() => {
    if (transitionTimeout) clearTimeout(transitionTimeout);
  });

  const setDotRef = (index: number) => (el: HTMLButtonElement) => {
    dotRefs.set(index, el);
  };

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
        classList={{ 'carousel-dots-indicator--ready': isReady() }}
        style={{
          transform: `translateX(${indicatorPos().left}px) translateY(-50%)`,
          width: `${indicatorPos().width}px`,
        }}
      />

      <For each={visibleDots()}>
        {(dot) => (
          <button
            ref={setDotRef(dot.index)}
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
            onClick={() => props.onDotClick?.(dot.index)}
          />
        )}
      </For>
    </div>
  );
}

export default CarouselDots;
