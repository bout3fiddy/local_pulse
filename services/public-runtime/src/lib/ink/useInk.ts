import { createEffect, onCleanup, onMount } from 'solid-js';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';
import { theme } from '@/lib/theme';
import { INK_PALETTES } from './palette';
import { BOILS, type Pen } from './pen';
import { sketch } from './sketch';

/** ~15fps is plenty for a small drawing. */
const FRAME_MS = 66;
/** The line wobbles at five drawings a second. */
const BOIL_FPS = 5;

interface InkOptions {
  /** Never animate, only repaint on resize and theme changes. */
  still?: boolean;
  /** Second shown when the drawing stands still. */
  rest?: number;
  /** Drawn on one of the ink bands, which stay dark in both themes. */
  onBand?: boolean;
  /** How hard the paper bites, 0..1. */
  bite?: number;
}

/**
 * Keep a small canvas inked: repaints on resize and theme change, animates only while on screen,
 * and holds still under reduced motion. Leaves the canvas blank where it cannot run.
 */
export function useInk(
  canvas: () => HTMLCanvasElement,
  draw: (pen: Pen, width: number, height: number, t: number) => void,
  { still = false, rest = 0, onBand = false, bite }: InkOptions = {},
): void {
  onMount(() => {
    if (!('ResizeObserver' in window) || !('IntersectionObserver' in window)) return;
    const el = canvas();
    const frozen = still || prefersReducedMotion();
    let raf = 0;
    let last = 0;

    const paint = () => {
      const t = frozen ? rest : performance.now() / 1000;
      const palette = INK_PALETTES[onBand ? 'dark' : theme()];
      sketch(el, { palette, boil: Math.floor(t * BOIL_FPS) % BOILS, bite }, (pen, width, height) =>
        draw(pen, width, height, t),
      );
    };
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      if (now - last < FRAME_MS) return;
      last = now;
      paint();
    };

    const visibility = new IntersectionObserver((entries) => {
      cancelAnimationFrame(raf);
      if (!frozen && entries[entries.length - 1].isIntersecting) raf = requestAnimationFrame(frame);
    });
    visibility.observe(el);
    const resize = new ResizeObserver(paint);
    resize.observe(el);
    createEffect(paint);

    onCleanup(() => {
      cancelAnimationFrame(raf);
      visibility.disconnect();
      resize.disconnect();
    });
  });
}
