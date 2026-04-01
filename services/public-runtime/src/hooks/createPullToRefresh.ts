import { createSignal, onMount, onCleanup } from 'solid-js';
import { isModalOpen } from '@/stores/modal';
import { MOBILE_BREAKPOINT } from '@/hooks/useMobile';

export type PtrPhase = 'idle' | 'pulling' | 'threshold-met' | 'settling';

export interface PullToRefreshOptions {
  contentRef: () => HTMLElement | undefined;
  onRefresh: () => Promise<void>;
  disabled?: () => boolean;
  threshold?: number;
  maxPull?: number;
  mobileOnly?: boolean;
}

export interface PullToRefreshState {
  phase: () => PtrPhase;
  pullDistance: () => number;
  progress: () => number;
}

const DEFAULT_THRESHOLD = 80;
const DEFAULT_MAX_PULL = 140;
const DAMPING = 0.5;
const HORIZONTAL_GUARD_RATIO = 1.2;
const HORIZONTAL_GUARD_MIN_Y = 20;

export function createPullToRefresh(options: PullToRefreshOptions): PullToRefreshState {
  const threshold = options.threshold ?? DEFAULT_THRESHOLD;
  const maxPull = options.maxPull ?? DEFAULT_MAX_PULL;
  const mobileOnly = options.mobileOnly ?? true;
  const isDisabled = options.disabled ?? isModalOpen;

  const [phase, setPhase] = createSignal<PtrPhase>('idle');
  const [pullDistance, setPullDistance] = createSignal(0);
  const [progress, setProgress] = createSignal(0);

  let startY = 0;
  let startX = 0;
  let rafPending = false;
  let gestureAborted = false;
  let crossedThreshold = false;

  function applyTransform(distance: number) {
    const el = options.contentRef();
    if (!el) return;
    if (rafPending) return;
    rafPending = true;
    requestAnimationFrame(() => {
      rafPending = false;
      el.style.transform = distance > 0 ? `translateY(${distance}px)` : '';
    });
  }

  function cleanupGestureListeners() {
    document.removeEventListener('touchmove', onTouchMove);
    document.removeEventListener('touchend', onTouchEnd);
    document.removeEventListener('touchcancel', onTouchEnd);
  }

  function settle() {
    const el = options.contentRef();
    if (!el) {
      setPhase('idle');
      setPullDistance(0);
      setProgress(0);
      return;
    }

    setPhase('settling');
    el.classList.add('ptr-content--settling');
    el.style.transform = '';

    const onTransitionEnd = () => {
      el.removeEventListener('transitionend', onTransitionEnd);
      el.classList.remove('ptr-content--settling');
      setPhase('idle');
      setPullDistance(0);
      setProgress(0);
    };

    el.addEventListener('transitionend', onTransitionEnd, { once: true });
    // Safety: if transitionend doesn't fire (e.g. no transform change), clean up after timeout
    setTimeout(() => {
      el.removeEventListener('transitionend', onTransitionEnd);
      el.classList.remove('ptr-content--settling');
      if (phase() === 'settling') {
        setPhase('idle');
        setPullDistance(0);
        setProgress(0);
      }
    }, 400);
  }

  function onTouchMove(e: TouchEvent) {
    if (gestureAborted) return;

    // Multi-touch abort (pinch-zoom)
    if (e.touches.length > 1) {
      gestureAborted = true;
      cleanupGestureListeners();
      settle();
      return;
    }

    // If page has scrolled away from top mid-gesture, abort
    if (window.scrollY > 1) {
      gestureAborted = true;
      cleanupGestureListeners();
      settle();
      return;
    }

    const touch = e.touches[0];
    const deltaY = touch.clientY - startY;
    const deltaX = touch.clientX - startX;

    // Horizontal swipe guard — abort PTR for gallery swipes
    if (Math.abs(deltaX) > Math.abs(deltaY) * HORIZONTAL_GUARD_RATIO && deltaY < HORIZONTAL_GUARD_MIN_Y) {
      gestureAborted = true;
      cleanupGestureListeners();
      settle();
      return;
    }

    // Not pulling down — let browser handle (scroll up)
    if (deltaY <= 0) return;

    // Intercept the scroll for our pull gesture
    e.preventDefault();

    const displayDistance = Math.min(deltaY * DAMPING, maxPull);
    const currentProgress = Math.min(displayDistance / threshold, 1);

    setPullDistance(displayDistance);
    setProgress(currentProgress);
    applyTransform(displayDistance);

    if (displayDistance >= threshold && !crossedThreshold) {
      crossedThreshold = true;
      setPhase('threshold-met');
      // Haptic feedback (Android only, no-op elsewhere)
      navigator.vibrate?.(10);
    } else if (displayDistance < threshold && crossedThreshold) {
      crossedThreshold = false;
      setPhase('pulling');
    } else if (phase() === 'idle') {
      setPhase('pulling');
    }
  }

  function onTouchEnd() {
    cleanupGestureListeners();

    const currentPhase = phase();
    if (gestureAborted || currentPhase === 'idle') return;

    if (currentPhase === 'threshold-met') {
      // Fire-and-forget: snap back immediately, refresh silently in background
      options.onRefresh().catch(() => {});
    }
    settle();
  }

  function onTouchStart(e: TouchEvent) {
    // Only single-finger touches
    if (e.touches.length !== 1) return;

    // Gate: must be at scroll top
    if (window.scrollY > 1) return;

    // Gate: not disabled (modals, etc.)
    if (isDisabled()) return;

    // Gate: mobile only
    if (mobileOnly && window.innerWidth >= MOBILE_BREAKPOINT) return;

    // Gate: not already in a gesture
    const currentPhase = phase();
    if (currentPhase !== 'idle') return;

    startY = e.touches[0].clientY;
    startX = e.touches[0].clientX;
    gestureAborted = false;
    crossedThreshold = false;

    // Dynamic non-passive touchmove — only during gesture, never degrades normal scrolling
    document.addEventListener('touchmove', onTouchMove, { passive: false });
    document.addEventListener('touchend', onTouchEnd, { passive: true });
    document.addEventListener('touchcancel', onTouchEnd, { passive: true });
  }

  onMount(() => {
    document.addEventListener('touchstart', onTouchStart, { passive: true });
  });

  onCleanup(() => {
    document.removeEventListener('touchstart', onTouchStart);
    cleanupGestureListeners();

    // Reset any lingering transform
    const el = options.contentRef();
    if (el) {
      el.style.transform = '';
      el.classList.remove('ptr-content--settling');
    }
  });

  return { phase, pullDistance, progress };
}
