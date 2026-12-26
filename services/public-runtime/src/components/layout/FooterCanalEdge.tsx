import { onCleanup, onMount } from 'solid-js';
import { cat, duckling } from '@/lib/ink/critters';
import { createFigures } from '@/lib/ink/figures';
import { ease, lerp, pop, rnd, wrap } from '@/lib/ink/math';
import type { Pen } from '@/lib/ink/pen';
import { useInk } from '@/lib/ink/useInk';
import { WATER_DEPTH, pour, ripples } from '@/lib/ink/water';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';
import { createCanalMoods } from './canalMoods';

const { sin, cos, hypot } = Math;

const CONTAINER_WIDTH = 1200;
/** Seconds a splash hangs in the air. */
const SPLASH = 0.6;

/** Is the pointer within `radius` of this spot on the canvas? */
type Near = (x: number, y: number, radius: number) => boolean;

/** The squiggles a purr makes, and a heart now and then. */
function purrs(pen: Pen, t: number, bliss: number) {
  const { glyph } = createFigures(pen);
  for (let i = 0; i < 3; i++) {
    const u = wrap(t / 2.1 + i / 3, 1);
    pen.seed = 93300 + i * 20;
    pen.alpha = bliss * (1 - ease((u - 0.55) / 0.45));
    pen.at(
      -34 - u * 22 + sin(u * 9 + i) * 4,
      -26 - u * 42,
      () => (i === 1 ? glyph(4, pen.palette.coral) : glyph(3, pen.palette.rain)),
      sin(t * 3 + i * 2) * 0.2,
      pop(u * 5) * 0.62,
    );
  }
  pen.alpha = 1;
}

function splash(pen: Pen, seconds: number) {
  const u = seconds / SPLASH;
  if (u <= 0 || u >= 1) return;
  for (let i = 0; i < 7; i++) {
    const reach = (i - 3) * 9 + (rnd(i + 40) - 0.5) * 6;
    const height = 74 + rnd(i + 60) * 60;
    pen.dot(reach * (0.4 + u), 2 - height * u * (1 - u), 2.7 * (1 - u * 0.5), pen.palette.rain);
  }
  pen.seed = 94200;
  const ring = 16 + u * 24;
  pen.ink([[-ring, 5], [-ring * 0.4, 9], [ring * 0.4, 9], [ring, 5]], 2, { c: pen.palette.rain, a: 1 - u });
}

/** The footer band is the canal: a wavy waterline, a mooring post with a cat, one stray duckling. */
function createCanalEdge(near: Near) {
  const moods = createCanalMoods();

  return (pen: Pen, width: number, height: number, t: number) => {
    const { palette: C, g } = pen;
    const narrow = width < 768;
    const k = narrow ? 0.8 : 0.96;
    const y = height - WATER_DEPTH;
    const margin = narrow ? 20 : 24;
    const edge = width > CONTAINER_WIDTH + margin * 2 ? (width + CONTAINER_WIDTH) / 2 : width - margin;
    const post = edge - 40 * k;

    // At rest (t = 0) the duckling waits beside the post.
    const phase = t * 0.045 + 1.4;
    const x = t === 0 ? post - 130 * k : lerp(-40, post - 74 * k, 0.5 - 0.5 * cos(phase));
    const heading = t === 0 || sin(phase) > 0 ? 1 : -1;

    const { bliss, dive, splashes } = moods(t, near(post, y - 56 * k, 42), near(x, y - 6 * k, 30));

    ripples(pen, width, y);

    pen.at(post, y, () => {
      pen.seed = 93000;
      pen.shape([[-15, 12], [-14, -12], [-15, -30], [15, -31], [14, -10], [15, 12]], 2.2, C.ochre, { poly: true });
      pen.ink([[-14, -19], [0, -16], [15, -20]], 3, { c: C.coral });
      pen.ink([[-14, -13], [0, -10], [15, -14]], 1.4);
      pen.ink([[-27, 12], [-7, 15], [8, 11], [28, 14]], 2, { c: C.rain, a: 0.9 });
      pen.seed = 93100;
      const look = -0.12 + sin(t * 0.5) * 0.08;
      pen.at(2, -30, () => {
        cat(pen, t, 0, lerp(look, 0.12 + sin(t * 3) * 0.06, bliss), bliss);
        if (bliss > 0) purrs(pen, t, bliss);
      });
    }, 0, k);

    pen.seed = 94000;
    pen.at(x, y + 6, () => {
      g.save();
      if (dive > 0) {
        // What goes under is out of sight.
        g.beginPath();
        g.rect(-60, -90, 120, 98);
        g.clip();
      }
      pen.at(0, dive * 7, () => duckling(pen, t, 0, dive));
      g.restore();
      splashes.forEach((seconds) => splash(pen, seconds));
    }, 0, heading * k, k);

    pour(pen, width, height, y);
  };
}

/**
 * Decorative top edge of the footer. The canvas never takes a click from the page under it: it only
 * looks at where the pointer is, and whoever pets the cat or pokes the duckling finds out.
 */
export default function FooterCanalEdge() {
  let canvas!: HTMLCanvasElement;
  let pointer: { x: number; y: number; hovers: boolean } | null = null;

  const near: Near = (x, y, radius) => {
    if (!pointer) return false;
    const { left, top } = canvas.getBoundingClientRect();
    return hypot(pointer.x - left - x, pointer.y - top - y) < radius;
  };
  const drawEdge = createCanalEdge(near);

  onMount(() => {
    if (prefersReducedMotion()) return;
    const listeners = new AbortController();
    const options = { passive: true, signal: listeners.signal };
    const point = ({ clientX, clientY, pointerType }: PointerEvent) => {
      pointer = { x: clientX, y: clientY, hovers: pointerType !== 'touch' };
    };
    document.addEventListener('pointerdown', point, options);
    document.addEventListener('pointermove', (event) => event.pointerType !== 'touch' && point(event), options);
    // A finger "leaves" as soon as it lifts, often before the next drawing: that tap still counts.
    const leave = ({ pointerType }: PointerEvent) => {
      if (pointerType !== 'touch') pointer = null;
    };
    document.documentElement.addEventListener('pointerleave', leave, options);
    onCleanup(() => listeners.abort());
  });

  useInk(
    () => canvas,
    (...drawing) => {
      drawEdge(...drawing);
      // A tap is over once it has been seen; a mouse stays where it is.
      if (!pointer?.hovers) pointer = null;
    },
    { bite: 0 },
  );
  return <canvas ref={canvas} class="site-footer-canal" aria-hidden="true" />;
}
