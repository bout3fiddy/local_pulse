/** A kayak with three ducklings in tow. */
import { createFigures } from '@/lib/ink/figures';
import { duckling } from '@/lib/ink/critters';
import { wrap } from '@/lib/ink/math';
import { PUPIL } from '@/lib/ink/palette';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { sin, abs, PI } = Math;

export const kayak: Act = (pen, stage) => {
  const { ink, shape, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl, xr, lanes } = stage;
  const { wharfY: WY } = anchors;
  const { hose, head, locks } = createFigures(pen);

  function kayaker(t: number) {
    const a = sin(t * 3.1),
      r = a * 0.075;
    at(
      0,
      sin(t * 2.2) * 1.8,
      () => {
        ink([[-9, -22], [-19, -27], [-16, -36 + a * 4]], 3.4, { blunt: true });
        shape([[-15, 0], [-15, -20], [-7, -34], [8, -34], [14, -18], [14, 0]], 2.1, C.yel);
        ink([[1, -33], [2, -4]], 1.4, { c: PUPIL });
        [-24, -13].forEach((y) =>
          ink([[-6, y], [9, y]], 1.6, { c: PUPIL }),
        );
        at(1, -34, () => {
          locks(-11, -16, 6, 2.2, 3.6, 17, 151, t, 2);
          head(1.02, { nose: 'hook', skin: 0, tilt: -r * 2.4, brow: 4 + a * 2, ex: 1.6, ey: 1 + a, open: a > 0.55 });
          at(
            0,
            0,
            () => {
              shape([[-18, -31], [-15, -47], [-2, -53], [9, -47], [12, -37]], 2, C.teal);
              ink([[-19, -31], [-3, -37], [13, -36]], 4);
              dot(-5, -57, 5);
            },
            -r * 2.4,
          );
        });
        shape(
          [[-74, -17], [-46, -5], [0, -2], [46, -5], [74, -18], [56, 5], [26, 12], [-26, 12], [-56, 5]],
          2.3,
          C.coral,
          { dx: 2, dy: 3 },
        );
        ink([[-54, 0], [0, 4], [54, 0]], 1.2);
        ink([[-17, -4], [0, -7], [17, -4]], 2);
        at(
          11,
          -21,
          () => {
            ink([[-56, 0], [56, 0]], 2.7, { blunt: true });
            [-1, 1].forEach((s) =>
              shape(
                [[s * 50, -5], [s * 66, -7], [s * 74, 0], [s * 66, 7], [s * 50, 5]],
                1.8,
                C.ochre,
                { dx: 1, dy: 1 },
              ),
            );
          },
          a * 0.42,
        );
        hose(5, -26, 20, -21 + a * 7, 5, 3.6);
        dot(20, -20 + a * 7, 3.4);
        dot(-16 + 4, -30 - a * 5, 3.2);
        const u = ((t * 3.1) / PI) % 1,
          s = a > 0 ? 1 : -1;
        if (abs(a) > 0.5)
          for (let i = 0; i < 4; i++)
            ink([[11 + s * (56 + i * 7), 6 - i * 3 * u], [11 + s * (58 + i * 8), -2 - i * 4]], 1.7, { c: C.teal });
      },
      r,
    );
  }

  function draw(t: number) {
    const y = WY + lanes.boat,
      x = xl - 330 + wrap(L.boat - xl + 330 - (t - OPENING) * 40, xr - xl + 460);
    pen.seed = 22000;
    at(x, y, () => kayaker(t), 0, -1, 1);
    pen.seed = 23500;
    for (let i = 0; i < 4; i++)
      ink(
        [
          [x - 70 + i * 34, y + 10 + (i % 2) * 5], [x - 54 + i * 34, y + 13 + (i % 2) * 5],
          [x - 40 + i * 34, y + 9 + (i % 2) * 5],
        ],
        1.9,
        { c: C.teal },
      );
    for (let i = 0; i < 3; i++) {
      pen.seed = 24000 + i * 100;
      at(x + 112 + i * 42 + sin(t * 1.6 + i * 2) * 4, y + 3 + (i % 2) * 5, () => duckling(pen, t, i), 0, -1.08, 1.08);
    }
  }

  return { draw };
};
