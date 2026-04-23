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
  /** True for detail surface (defer upgrade until the gallery scrolls
   * into view); false for card surface (defer upgrade until the user
   * interacts with the card — see `hasUserInteracted`). */
  readonly shouldDefer: Accessor<boolean>;
  /** Required for card surface (`shouldDefer=false`): flips the upgrade
   * when the user swipes, scrolls, or nav-clicks the card gallery.
   * Ignored on detail surface. */
  readonly hasUserInteracted?: Accessor<boolean>;
}

/**
 * Orchestrates the "upgrade the poster to a real <video>" decision.
 *
 * Detail surface: wait until the gallery intersects the viewport, then
 * schedule the upgrade during the next idle window (or after a short
 * fallback timeout on browsers without requestIdleCallback). Card
 * surface: start on the static poster preview, then upgrade the active
 * slide to a real `<video>` once the user interacts (swipe, scroll, or
 * nav click).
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
    if (!args.hasVideo()) {
      setShouldLoadVideo(false);
      return;
    }
    if (shouldLoadVideo()) return;
    if (!canPrefetch()) return;

    // Card surface: the gallery is already on-screen; wait for the
    // user to interact before upgrading the active slide to <video>.
    if (!args.shouldDefer()) {
      if (args.hasUserInteracted?.()) setShouldLoadVideo(true);
      return;
    }

    // Detail surface: defer until the gallery intersects the viewport,
    // then schedule the upgrade during an idle window.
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

  onCleanup(clearPrefetchTimers);

  return shouldLoadVideo;
}
