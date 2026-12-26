/** Swifts round the Dom tower, and the clouds that make room for the title. */
import { wrap } from '@/lib/ink/math';
import { smooth, type Pen } from '@/lib/ink/pen';
import type { Stage } from '../stage';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { sin, cos, max } = Math;

export const swifts: Act = (pen, stage) => {
  const { ink, at } = pen;
  const { plan: L } = stage;

  function swift(t: number, k: number) {
    const a = t * (0.62 + k * 0.13) + k * 2.4,
      w = L.bridge ? 150 : 74,
      x = L.dom + cos(a) * w + (L.bridge ? 24 + k * 36 : 0) + sin(a * 2.3) * 18,
      y = L.gy - 262 * L.domk + sin(a * 2) * 34 + k * 28;
    const dir = -sin(a) > 0 ? 1 : -1,
      f = sin(t * 11 + k) * (0.35 + 0.65 * max(0, sin(t * 0.9 + k * 2)));
    at(
      x,
      y,
      () => {
        ink([[-15, 6 + f * 7], [-7, -3 - f * 2], [1, 0], [8, -5 - f * 2], [17, 1 + f * 7]], 2.9, { j: 0.3 });
        ink([[-6, 3], [0, 0], [6, 0]], 3.2, { j: 0.2 });
        ink([[-10, 5], [-5, 2]], 1.2);
        ink([[-10, 2], [-5, 1]], 1.2);
      },
      cos(a * 2) * 0.35 * dir,
      dir * 0.95,
      0.95,
    );
  }

  return {
    draw(t) {
      pen.seed = 6000;
      swift(t, 0);
      pen.seed = 6100;
      swift(t, 1);
    },
  };
};

/** Drawn behind the scenery, and faded by the scroll: the sky clears for the words. */
export function createClouds(pen: Pen, stage: Stage) {
  const { ink, wash, at, palette: C } = pen;
  const { plan: L, xl, xr, yt } = stage;

  function cloud(t: number, [x0, y0, k]: [number, number, number], sp: number) {
    const span = xr - xl + 260,
      x = xl - 130 + wrap(x0 - xl + 130 + (t - OPENING) * sp, span),
      y = y0 + yt * 0.35;
    at(
      x,
      y,
      () => {
        ink(
          [
            [-62, 12], [-70, 2], [-56, -8], [-46, -6], [-42, -22], [-20, -28], [-8, -16], [6, -26], [26, -20],
            [28, -6], [48, -10], [58, 4], [48, 13],
          ],
          2,
        );
        ink([[-48, 17], [-10, 19], [32, 16]], 1.7);
        ink([[-28, -10], [-20, -15], [-12, -8]], 1.2);
        wash(smooth([[-40, 10], [-20, 0], [18, -2], [36, 9]], true), C.teal, { a: 0.4, dy: 3 });
      },
      0,
      k,
    );
  }

  return (t: number, alpha: number) => {
    if (alpha <= 0) return;
    L.clouds.forEach((c, i) => {
      pen.seed = 5000 + i * 100;
      pen.alpha = alpha;
      cloud(t, c, 5 - i * 2);
    });
    pen.alpha = 1;
  };
}
