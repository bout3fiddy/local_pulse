import { onCleanup, onMount } from 'solid-js';

/**
 * Drives the "sticky footer while scrolling" pattern used on Landing once
 * the user opts into infinite scroll.
 *
 * Behaviour:
 *   - Above `TOP_THRESHOLD`  → unsticks (never stuck near the page header)
 *   - Within `BOTTOM_THRESHOLD` of the page bottom → force-stuck
 *   - Scrolling up more than `DELTA_THRESHOLD` → unsticks
 *   - Scrolling down more than `DELTA_THRESHOLD` → sticks
 *
 * The thresholds are tuned to defeat rubber-band jitter on mobile. The hook
 * is a no-op on the server; it attaches the listener on mount and removes
 * it on cleanup.
 */

// Tuning constants — small-enough thresholds that the UI feels responsive,
// large-enough that rubber-band scrolling doesn't churn the sticky state.
const TOP_THRESHOLD = 80;
const BOTTOM_THRESHOLD = 120;
const DELTA_THRESHOLD = 4;

interface UseFooterStickyOnScrollArgs {
  /** Hook is a no-op while this returns false (pagination mode, etc.). */
  enabled: () => boolean;
  sticky: () => boolean;
  setSticky: (next: boolean) => void;
}

export function useFooterStickyOnScroll(args: UseFooterStickyOnScrollArgs): void {
  if (typeof window === 'undefined') return;

  let lastScrollY = 0;

  const handleScroll = () => {
    if (!args.enabled()) return;
    const y = window.scrollY;
    const delta = y - lastScrollY;
    lastScrollY = y;

    // Near the top of the page → always unstuck.
    if (y <= TOP_THRESHOLD) {
      if (args.sticky()) args.setSticky(false);
      return;
    }

    // Near the page bottom → always stuck, regardless of scroll direction.
    const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
    if (maxScroll > 0 && maxScroll - y <= BOTTOM_THRESHOLD) {
      if (!args.sticky()) args.setSticky(true);
      return;
    }

    // Mid-page → follow the scroll direction, ignoring jitter under the delta.
    if (delta < -DELTA_THRESHOLD && args.sticky()) {
      args.setSticky(false);
    } else if (delta > DELTA_THRESHOLD && !args.sticky()) {
      args.setSticky(true);
    }
  };

  onMount(() => {
    lastScrollY = window.scrollY;
    window.addEventListener('scroll', handleScroll, { passive: true });
  });
  onCleanup(() => {
    window.removeEventListener('scroll', handleScroll);
  });
}
