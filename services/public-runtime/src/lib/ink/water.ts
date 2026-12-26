/** The wavy edge where the page's paper meets an ink band: the footer, and later tonight. */
import { lerp, rnd, wob } from './math';
import { biteTooth } from './paper';
import type { Pen, Point } from './pen';

/** How far the band is drawn up into the strip above it, in pixels. */
export const WATER_DEPTH = 30;

/** Pencil strokes that thin out downwards, so the water runs into the flat band below. */
export function ripples(pen: Pen, width: number, y: number, seed = 0) {
  for (let row = 0; row < 3; row++) {
    const Y = y + 4 + row * 9;
    for (let x = -rnd(row + 700 + seed) * 150, i = 0; x < width; i++) {
      const q = row * 61 + i * 7 + 1900 + seed;
      const length = 70 + rnd(q) * 170;
      const dy = (rnd(q + 2) - 0.5) * 4;
      pen.seed = 91000 + (row * 60 + i) * 3;
      if (rnd(q + 1) < 0.78 - row * 0.24) {
        pen.ink([[x, Y], [x + length * 0.3, Y + dy], [x + length * 0.65, Y - dy * 0.6], [x + length, Y + dy * 0.4]], 2.8 - row * 0.5, {
          c: pen.palette.teal,
          a: 0.75 - row * 0.18,
          j: 1.3,
        });
      }
      x += length + 10 + rnd(q + 5) * 30;
    }
  }
}

/**
 * Pour the band's own colour in underneath everything drawn so far. It goes in last, so the paper
 * only bites the drawing and the strip meets the flat band without a seam.
 */
export function pour(pen: Pen, width: number, height: number, y: number, seed = 0) {
  const { g } = pen;
  const surface = Array.from({ length: 61 }, (_, i): Point => [
    lerp(-20, width + 20, i / 60),
    y + wob(77 + seed + pen.boil * 3, i * 0.9) * 1.6,
  ]);
  biteTooth(g, 0, 0.6);
  g.globalCompositeOperation = 'destination-over';
  g.fillStyle = getComputedStyle(g.canvas).getPropertyValue('--color-band-bg');
  pen.trace([...surface, [width + 20, height + 20], [-20, height + 20]]);
  g.fill();
  g.globalCompositeOperation = 'source-over';
}
