/**
 * Read-through helper for `(prefers-reduced-motion: reduce)`.
 *
 * Returns false on the server (no window) and on browsers without
 * `matchMedia`. Callers should gate auto-scroll, parallax, transcode
 * prefetch, and other motion-triggering side effects on this.
 */
export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
