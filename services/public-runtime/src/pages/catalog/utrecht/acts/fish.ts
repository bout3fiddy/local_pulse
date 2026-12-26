/** A fish jumps every few seconds, somewhere else, for no reason. */
import { wrap } from '@/lib/ink/math';
import { EYE, PUPIL } from '@/lib/ink/palette';
import { oval } from '@/lib/ink/pen';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { sin, cos, floor, PI, atan2 } = Math;

export const fish: Act = (pen, stage) => {
  const { ink, shape, dot, at, palette: C } = pen;
  const { plan: L, anchors, lanes } = stage;
  const { wharfY: WY } = anchors;

  function draw(t: number) {
    // every few seconds, somewhere else, for no reason
    const T = 5,
      q = t - OPENING + 0.45,
      u = wrap(q, T) / 0.95,
      i = wrap(floor(q / T), L.fish.length),
      x = L.fish[i],
      dir = i % 2 ? -1 : 1,
      y = WY + lanes.fish;
    pen.seed = 38000;
    if (u > 1.7) return;
    const drops = (X: number, w: number) => {
      if (w <= 0 || w >= 1) return;
      for (let j = 0; j < 6; j++) {
        const a = PI + 0.35 + j * 0.49,
          r = 6 + w * 22;
        ink(
          [[X + cos(a) * r * 0.8, y + sin(a) * r], [X + cos(a) * (r + 7) * 0.8, y + sin(a) * (r + 7)]],
          2,
          { c: C.rain, a: 1 - w },
        );
      }
      ink(oval(X, y + 3, 9 + w * 24, 2.5 + w * 4, 10), 1.6, { closed: true, c: C.rain, a: 1 - w });
    };
    if (u < 1) {
      const v = u * 2 - 1;
      at(
        x + dir * (u - 0.5) * 78,
        y - 66 * (1 - v * v),
        () => {
          shape(
            [[21, 0], [11, -9], [-5, -9], [-15, -2], [-28, -10], [-24, 0], [-28, 9], [-15, 3], [-4, 9], [11, 8]],
            2,
            C.coral,
            { dx: 1, dy: 1, k: 0.96 },
          );
          shape(oval(11, -3, 3.8, 4, 7), 1.1, null, { fill: EYE, c: PUPIL, j: 0.2 });
          dot(12, -3, 1.7, PUPIL);
          ink([[3, -6], [0, 0], [3, 6]], 1.4, { c: PUPIL });
          ink([[-3, -9], [-7, -16], [3, -10]], 1.6);
        },
        atan2(66 * 4 * v, 78) * dir,
        dir,
        1,
      );
    }
    drops(x - dir * 39, u / 0.6);
    drops(x + dir * 39, (u - 1) / 0.7);
  }

  return { draw };
};
