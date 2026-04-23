import { type Accessor, createEffect, createSignal, onCleanup, onMount } from 'solid-js';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';
import {
  calculateNextPosterMediaIndex,
  calculatePosterMediaActiveIndex,
  clearIntervalTimer,
  clearTimeoutTimer,
} from './posterMediaGalleryUtils';

const SCROLL_DEBOUNCE_MS = 40;
const AUTO_SCROLL_INTERVAL_MS = 4000;
const AUTO_SCROLL_RESET_DELAY_MS = 250;
const SWIPE_THRESHOLD_PX = 50;

interface UseGalleryAutoScrollArgs {
  /** The horizontally-scrolling track we attach the scroll listener to. */
  readonly trackRef: Accessor<HTMLElement | undefined>;
  /** Total media item count in the track. */
  readonly mediaCount: Accessor<number>;
  /** True when auto-scroll is allowed (multiple items, no video in the
   * track, etc.). The auto-advance interval only runs when this is true. */
  readonly allowAutoScroll: Accessor<boolean>;
  /** True on card surfaces — touch swipes then navigate the gallery. On
   * detail surfaces the native horizontal scroll already handles swipes. */
  readonly enableTouchSwipe: Accessor<boolean>;
}

export interface GalleryScrollHandlers {
  readonly activeIndex: Accessor<number>;
  readonly setActiveIndex: (value: number) => void;
  /** True after the user has swiped, scrolled, or nav-clicked the
   * gallery. Card surfaces gate video upgrades on this signal. */
  readonly hasUserInteracted: Accessor<boolean>;
  /** Jump the track to a specific item (smooth-scrolled). */
  readonly scrollToIndex: (index: number) => void;
  /** Move forward (+1) or back (-1) by one item. Marks the user as
   * having interacted, which disables auto-scroll. */
  readonly moveBy: (delta: number) => void;
  /** Pointer/focus handlers that pause auto-scroll while hovered. */
  readonly onPointerEnter: () => void;
  readonly onPointerLeave: () => void;
  readonly onFocusIn: () => void;
  readonly onFocusOut: () => void;
  /** Touch handlers — no-op on non-card surfaces. */
  readonly onTouchStart: (event: TouchEvent) => void;
  readonly onTouchEnd: (event: TouchEvent) => void;
}

/**
 * Owns the gallery's active-index + pause state + auto-scroll interval
 * + touch swipe detection. The parent component only has to wire the
 * returned handlers onto its root element and call `setActiveIndex`
 * when the list resets.
 *
 * Auto-scroll honours `prefers-reduced-motion` and pauses on hover,
 * focus, and explicit user navigation (moveBy, swipe).
 */
export function useGalleryAutoScroll(args: UseGalleryAutoScrollArgs): GalleryScrollHandlers {
  const [activeIndex, setActiveIndex] = createSignal(0);
  const [isPaused, setIsPaused] = createSignal(false);
  const [hasUserInteracted, setHasUserInteracted] = createSignal(false);
  const [isAutoScrolling, setIsAutoScrolling] = createSignal(false);

  let scrollTimeout: ReturnType<typeof setTimeout> | null = null;
  let autoScrollInterval: ReturnType<typeof setInterval> | null = null;
  let autoScrollResetTimeout: ReturnType<typeof setTimeout> | null = null;
  let touchStartX = 0;
  let touchStartY = 0;

  const updateActiveIndex = () => {
    const track = args.trackRef();
    if (!track) return;
    setActiveIndex(
      calculatePosterMediaActiveIndex(track.scrollLeft, track.clientWidth, args.mediaCount()),
    );
  };

  const handleScroll = () => {
    if (isAutoScrolling()) {
      autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
      autoScrollResetTimeout = setTimeout(() => {
        setIsAutoScrolling(false);
      }, AUTO_SCROLL_RESET_DELAY_MS);
    } else {
      setHasUserInteracted(true);
    }
    scrollTimeout = clearTimeoutTimer(scrollTimeout);
    scrollTimeout = setTimeout(updateActiveIndex, SCROLL_DEBOUNCE_MS);
  };

  const scrollToIndex = (index: number) => {
    const track = args.trackRef();
    if (!track) return;
    const width = track.clientWidth || 1;
    track.scrollTo({ left: width * index, behavior: 'smooth' });
  };

  const moveBy = (delta: number) => {
    const next = activeIndex() + delta;
    if (next < 0 || next >= args.mediaCount()) return;
    setHasUserInteracted(true);
    scrollToIndex(next);
  };

  const autoAdvance = () => {
    const count = args.mediaCount();
    if (count <= 1) return;
    const nextIndex = calculateNextPosterMediaIndex(activeIndex(), count);
    setIsAutoScrolling(true);
    scrollToIndex(nextIndex);
    autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
    autoScrollResetTimeout = setTimeout(() => {
      setIsAutoScrolling(false);
    }, AUTO_SCROLL_RESET_DELAY_MS * 4);
  };

  const shouldAutoScroll = (): boolean => {
    if (!args.allowAutoScroll()) return false;
    if (isPaused() || hasUserInteracted()) return false;
    return !prefersReducedMotion();
  };

  const clearAutoScrollTimers = () => {
    autoScrollInterval = clearIntervalTimer(autoScrollInterval);
    autoScrollResetTimeout = clearTimeoutTimer(autoScrollResetTimeout);
  };

  onMount(() => {
    const track = args.trackRef();
    if (track) track.addEventListener('scroll', handleScroll, { passive: true });
  });

  createEffect(() => {
    const count = args.mediaCount();
    if (count === 0) return;
    if (activeIndex() >= count) setActiveIndex(count - 1);
  });

  createEffect(() => {
    clearAutoScrollTimers();
    if (!shouldAutoScroll()) return;
    autoScrollInterval = setInterval(autoAdvance, AUTO_SCROLL_INTERVAL_MS);
  });

  onCleanup(() => {
    scrollTimeout = clearTimeoutTimer(scrollTimeout);
    clearAutoScrollTimers();
    args.trackRef()?.removeEventListener('scroll', handleScroll);
  });

  const onTouchStart = (event: TouchEvent) => {
    touchStartX = event.touches[0].clientX;
    touchStartY = event.touches[0].clientY;
  };

  const onTouchEnd = (event: TouchEvent) => {
    if (!args.enableTouchSwipe()) return;
    const dx = event.changedTouches[0].clientX - touchStartX;
    const dy = event.changedTouches[0].clientY - touchStartY;
    if (Math.abs(dx) > SWIPE_THRESHOLD_PX && Math.abs(dx) > Math.abs(dy) * 1.5) {
      setHasUserInteracted(true);
      moveBy(dx < 0 ? 1 : -1);
    }
  };

  return {
    activeIndex,
    setActiveIndex,
    hasUserInteracted,
    scrollToIndex,
    moveBy,
    onPointerEnter: () => setIsPaused(true),
    onPointerLeave: () => setIsPaused(false),
    onFocusIn: () => setIsPaused(true),
    onFocusOut: () => setIsPaused(false),
    onTouchStart,
    onTouchEnd,
  };
}
