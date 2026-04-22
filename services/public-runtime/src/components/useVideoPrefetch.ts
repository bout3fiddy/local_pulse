import { type Accessor, createEffect, createSignal, onCleanup } from 'solid-js';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';

const PREFETCH_ROOT_MARGIN = '240px';
const PREFETCH_IDLE_TIMEOUT_MS = 2000;
const PREFETCH_FALLBACK_DELAY_MS = 600;

interface UseVideoPrefetchArgs {
  /** The scrolling track container we observe for intersection. */
  readonly containerRef: Accessor<HTMLElement | undefined>;
  /** True when at least one media item in the gallery is a video. */
  readonly hasVideo: Accessor<boolean>;
  /** True for detail surface (defer until the gallery scrolls into view);
   * false for card surface (never upgrade — cards autoplay the poster preview). */
  readonly shouldDefer: Accessor<boolean>;
}

/**
 * Orchestrates the "upgrade the poster to a real <video>" decision.
 *
 * Detail surface: wait until the gallery intersects the viewport, then
 * schedule the upgrade during the next idle window (or after a short
 * fallback timeout on browsers without requestIdleCallback). Card
 * surface: never upgrade — the card auto-plays the poster preview.
 *
 * Also honours `prefers-reduced-motion` and Save-Data / slow-network
 * hints via `shouldPrefetch(connection)`.
 */
export function useVideoPrefetch(args: UseVideoPrefetchArgs): Accessor<boolean> {
  const [shouldLoadVideo, setShouldLoadVideo] = createSignal(false);
  let fallbackTimeout: ReturnType<typeof setTimeout> | null = null;
  let idleCallbackId: number | null = null;

  const clearPrefetchTimers = () => {
    if (fallbackTimeout !== null) {
      clearTimeout(fallbackTimeout);
      fallbackTimeout = null;
    }
    if (
      idleCallbackId !== null &&
      typeof window !== 'undefined' &&
      'cancelIdleCallback' in window
    ) {
      window.cancelIdleCallback(idleCallbackId);
      idleCallbackId = null;
    }
  };

  const canPrefetch = (): boolean => {
    if (typeof window === 'undefined') return false;
    if (!shouldPrefetch(getNavigatorConnection())) return false;
    return !prefersReducedMotion();
  };

  const schedulePrefetch = () => {
    if (shouldLoadVideo()) return;
    const load = () => {
      clearPrefetchTimers();
      setShouldLoadVideo(true);
    };
    if (typeof window !== 'undefined' && 'requestIdleCallback' in window) {
      idleCallbackId = window.requestIdleCallback(load, { timeout: PREFETCH_IDLE_TIMEOUT_MS });
      return;
    }
    fallbackTimeout = setTimeout(load, PREFETCH_FALLBACK_DELAY_MS);
  };

  createEffect(() => {
    if (!args.shouldDefer()) {
      setShouldLoadVideo(false);
      return;
    }
    if (!args.hasVideo() || !canPrefetch()) return;
    if (shouldLoadVideo()) return;

    if (typeof IntersectionObserver === 'undefined') {
      schedulePrefetch();
      return;
    }

    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          schedulePrefetch();
          obs.disconnect();
        }
      },
      { rootMargin: PREFETCH_ROOT_MARGIN },
    );
    const el = args.containerRef();
    if (el) obs.observe(el);
    onCleanup(() => obs.disconnect());
  });

  createEffect(() => {
    if (!args.hasVideo()) setShouldLoadVideo(false);
  });

  onCleanup(clearPrefetchTimers);

  return shouldLoadVideo;
}
