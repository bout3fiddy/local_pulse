import { createEffect, onCleanup, onMount } from 'solid-js';
import { cat, duckling } from '@/lib/ink/critters';
import { lerp, rnd, wob } from '@/lib/ink/math';
import { INK_PALETTES } from '@/lib/ink/palette';
import { biteTooth } from '@/lib/ink/paper';
import { BOILS, type Pen, type Point } from '@/lib/ink/pen';
import { sketch } from '@/lib/ink/sketch';
import { prefersReducedMotion } from '@/lib/prefersReducedMotion';
import { theme } from '@/lib/theme';

const FRAME_MS = 66;
const CONTAINER_WIDTH = 1200;

/** The footer band is the canal: a wavy waterline, a mooring post with a cat, one stray duckling. */
function canalEdge(pen: Pen, width: number, height: number, t: number, water: string, still: boolean) {
  const { palette: C } = pen;
  const narrow = width < 768;
  const k = narrow ? 0.8 : 0.96;
  const y = height - 30;
  const margin = narrow ? 20 : 24;
  const edge = width > CONTAINER_WIDTH + margin * 2 ? (width + CONTAINER_WIDTH) / 2 : width - margin;
  const post = edge - 40 * k;

  const surface = Array.from({ length: 61 }, (_, i): Point => [
    lerp(-20, width + 20, i / 60),
    y + wob(77 + pen.boil * 3, i * 0.9) * 1.6,
  ]);

  // Pencil strokes thin out downwards, so the water runs into the flat footer band.
  for (let row = 0; row < 3; row++) {
    const Y = y + 4 + row * 9;
    for (let x = -rnd(row + 700) * 150, i = 0; x < width; i++) {
      const q = row * 61 + i * 7 + 1900;
      const length = 70 + rnd(q) * 170;
      const dy = (rnd(q + 2) - 0.5) * 4;
      pen.seed = 91000 + (row * 60 + i) * 3;
      if (rnd(q + 1) < 0.78 - row * 0.24) {
        pen.ink([[x, Y], [x + length * 0.3, Y + dy], [x + length * 0.65, Y - dy * 0.6], [x + length, Y + dy * 0.4]], 2.8 - row * 0.5, {
          c: C.teal,
          a: 0.75 - row * 0.18,
          j: 1.3,
        });
      }
      x += length + 10 + rnd(q + 5) * 30;
    }
  }

  pen.at(post, y, () => {
    pen.seed = 93000;
    pen.shape([[-15, 12], [-14, -12], [-15, -30], [15, -31], [14, -10], [15, 12]], 2.2, C.ochre, { poly: true });
    pen.ink([[-14, -19], [0, -16], [15, -20]], 3, { c: C.coral });
    pen.ink([[-14, -13], [0, -10], [15, -14]], 1.4);
    pen.ink([[-27, 12], [-7, 15], [8, 11], [28, 14]], 2, { c: C.rain, a: 0.9 });
    pen.seed = 93100;
    pen.at(2, -30, () => cat(pen, t, 0, -0.12 + Math.sin(t * 0.5) * 0.08));
  }, 0, k);

  const phase = t * 0.045 + 1.4;
  const x = still ? post - 130 * k : lerp(-40, post - 74 * k, 0.5 - 0.5 * Math.cos(phase));
  const heading = still || Math.sin(phase) > 0 ? 1 : -1;
  pen.seed = 94000;
  pen.at(x, y + 6, () => duckling(pen, t, 0), 0, heading * k, k);

  // The water goes in last, underneath, so the paper only bites the drawing and the strip
  // meets the flat footer band without a seam.
  biteTooth(pen.g, 0, 0.6);
  pen.g.globalCompositeOperation = 'destination-over';
  pen.g.fillStyle = water;
  pen.trace([...surface, [width + 20, height + 20], [-20, height + 20]]);
  pen.g.fill();
  pen.g.globalCompositeOperation = 'source-over';
}

/** Decorative top edge of the footer. Draws only while on screen, and once under reduced motion. */
export default function FooterCanalEdge() {
  let canvas!: HTMLCanvasElement;

  onMount(() => {
    if (!('ResizeObserver' in window) || !('IntersectionObserver' in window)) return;
    const still = prefersReducedMotion();
    let raf = 0;
    let last = 0;

    const draw = () => {
      const t = still ? 0 : performance.now() / 1000;
      const water = getComputedStyle(canvas).getPropertyValue('--color-band-bg');
      sketch(canvas, { palette: INK_PALETTES[theme()], boil: Math.floor(t * 5) % BOILS, bite: 0 }, (pen, w, h) =>
        canalEdge(pen, w, h, t, water, still),
      );
    };
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      if (now - last < FRAME_MS) return;
      last = now;
      draw();
    };

    const visibility = new IntersectionObserver((entries) => {
      cancelAnimationFrame(raf);
      if (!still && entries[entries.length - 1].isIntersecting) raf = requestAnimationFrame(frame);
    });
    visibility.observe(canvas);
    const resize = new ResizeObserver(draw);
    resize.observe(canvas);
    createEffect(draw);

    onCleanup(() => {
      cancelAnimationFrame(raf);
      visibility.disconnect();
      resize.disconnect();
    });
  });

  return <canvas ref={canvas} class="site-footer-canal" aria-hidden="true" />;
}
