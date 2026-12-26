import { cat, duckling } from '@/lib/ink/critters';
import { lerp } from '@/lib/ink/math';
import type { Pen } from '@/lib/ink/pen';
import { useInk } from '@/lib/ink/useInk';
import { WATER_DEPTH, pour, ripples } from '@/lib/ink/water';

const CONTAINER_WIDTH = 1200;

/** The footer band is the canal: a wavy waterline, a mooring post with a cat, one stray duckling. */
function canalEdge(pen: Pen, width: number, height: number, t: number) {
  const { palette: C } = pen;
  const narrow = width < 768;
  const k = narrow ? 0.8 : 0.96;
  const y = height - WATER_DEPTH;
  const margin = narrow ? 20 : 24;
  const edge = width > CONTAINER_WIDTH + margin * 2 ? (width + CONTAINER_WIDTH) / 2 : width - margin;
  const post = edge - 40 * k;

  ripples(pen, width, y);

  pen.at(post, y, () => {
    pen.seed = 93000;
    pen.shape([[-15, 12], [-14, -12], [-15, -30], [15, -31], [14, -10], [15, 12]], 2.2, C.ochre, { poly: true });
    pen.ink([[-14, -19], [0, -16], [15, -20]], 3, { c: C.coral });
    pen.ink([[-14, -13], [0, -10], [15, -14]], 1.4);
    pen.ink([[-27, 12], [-7, 15], [8, 11], [28, 14]], 2, { c: C.rain, a: 0.9 });
    pen.seed = 93100;
    pen.at(2, -30, () => cat(pen, t, 0, -0.12 + Math.sin(t * 0.5) * 0.08));
  }, 0, k);

  // At rest (t = 0) the duckling waits beside the post.
  const phase = t * 0.045 + 1.4;
  const x = t === 0 ? post - 130 * k : lerp(-40, post - 74 * k, 0.5 - 0.5 * Math.cos(phase));
  const heading = t === 0 || Math.sin(phase) > 0 ? 1 : -1;
  pen.seed = 94000;
  pen.at(x, y + 6, () => duckling(pen, t, 0), 0, heading * k, k);

  pour(pen, width, height, y);
}

/** Decorative top edge of the footer. */
export default function FooterCanalEdge() {
  let canvas!: HTMLCanvasElement;
  useInk(() => canvas, canalEdge, { bite: 0 });
  return <canvas ref={canvas} class="site-footer-canal" aria-hidden="true" />;
}
