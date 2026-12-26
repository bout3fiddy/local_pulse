/** Two friends in a rowing boat, one of them doing all the work. */
import { createFigures } from '@/lib/ink/figures';
import { wrap } from '@/lib/ink/math';
import { FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval, smooth, type Point } from '@/lib/ink/pen';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { sin, cos, max, PI, atan2 } = Math;

export const rowers: Act = (pen, stage) => {
  const { ink, wash, shape, blot, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl, xr, lanes } = stage;
  const { wharfY: WY } = anchors;
  const { hose, head, locks } = createFigures(pen);

  function rowers(t: number) {
    const p = t * 2.5,
      hx = -cos(p),
      hy = -sin(p),
      pull = max(0, sin(p)),
      lean = hx * 0.27;
    at(
      pull * 3,
      sin(t * 1.9) * 1.8,
      () => {
        const sw = sin(t * 1.9) * 0.16; // bow lantern
        ink([[82, -18], [92, -50], [101, -64], [111, -58]], 2.6, { blunt: true });
        at(
          111,
          -58,
          () => {
            wash(smooth(oval(0, 13, 25, 23, 8), true), C.yel, { a: 0.24, r: 4, k: 1, dx: 0, dy: 0 });
            ink([[0, 0], [0, 5]], 1.5);
            shape([[-6, 6], [-8, 21], [8, 21], [6, 6]], 1.8, C.yel, { poly: true, dx: 1, dy: 0 });
            ink([[-8, 6], [0, 1], [8, 6]], 2);
            ink([[-9, 22], [9, 22]], 2.1);
          },
          sw,
        );
        at(-54, -4, () => {
          // the captain, self-appointed
          hose(-6, -28, -20, -14, -5, 3.6);
          shape([[-15, 2], [-15, -20], [-7, -35], [8, -35], [15, -18], [15, 2]], 2.1, C.coral);
          [-24, -14].forEach((y) => {
            dot(4, y, 1.6);
            dot(-4, y, 1.6);
          });
          at(1, -35, () => {
            locks(-10, -14, 5, 2.2, 3.4, 15, 211, t, 2);
            head(1, { nose: 'bulb', skin: 2, open: sin(t * 1.25) > -0.2, brow: 3, tilt: -0.08 + sin(p) * 0.05, ex: 2 });
            at(
              0,
              0,
              () => {
                shape(
                  [[-27, -34], [-14, -39], [-1, -60], [12, -39], [24, -35], [10, -29], [-13, -28]],
                  2,
                  null,
                  { fill: FEATHER, poly: true, c: C.ink },
                );
                ink([[-13, -38], [0, -35], [12, -39]], 1.5, { c: PUPIL });
              },
              -0.08 + sin(p) * 0.05,
            );
          });
          hose(6, -29, 33, -38 + sin(p) * 3, 4, 3.6);
          ink([[33, -38 + sin(p) * 3], [42, -40 + sin(p) * 3]], 2.6);
        });
        at(
          26,
          -4,
          () => {
            // the engine
            shape([[-15, 2], [-14, -20], [-7, -35], [8, -35], [14, -18], [15, 2]], 2.1, null, { fill: FEATHER });
            [-26, -18, -10].forEach((y) =>
              ink([[-13, y], [0, y + 2], [13, y]], 3, { c: C.teal, j: 0.4 }),
            );
            at(1, -35, () => {
              locks(-4, -26, 11, 2.4, 5.2, 21, 241, t, 2.1);
              head(1, {
                nose: 'spike',
                skin: 0,
                open: pull > 0.3,
                brow: pull * 5,
                shut: pull > 0.72,
                tilt: 0.1 - hx * 0.1,
              });
              at(
                0,
                0,
                () =>
                  ink([[-17, -30], [0, -35], [14, -33]], 4.4, { c: C.coral, j: 0.4 }),
                0.1 - hx * 0.1,
              );
            });
            for (let i = 0; i < 3; i++) {
              const u = (t * 0.8 + i / 3) % 1;
              ink(
                [[-20 - u * 15, -70 - sin(u * PI) * 13], [-23 - u * 16, -66 - sin(u * PI) * 13]],
                2,
                { c: C.rain, a: 1 - u },
              );
            }
          },
          lean,
          -1,
          1,
        );
        at(63, -17, () => {
          // the lookout
          const y = sin(t * 3) * 1.6;
          ink([[-15, 3], [-24, -9], [-22 + sin(t * 15) * 5, -20]], 4, { blunt: true, c: FEATHER, j: 0.4 });
          shape([[-19, 14], [-17, -4], [-4, -13], [8, -9], [10, 14]], 1.9, null, { fill: FEATHER });
          at(
            7,
            -10 + y,
            () => {
              shape(
                [[-9, 2], [-10, -9], [-3, -17], [6, -16], [11, -9], [23, -6], [23, 1], [10, 4], [2, 7]],
                1.9,
                null,
                { fill: FEATHER },
              );
              blot(oval(23, -5, 4, 3.3, 7), PUPIL);
              dot(5, -8, 2.2, PUPIL);
              shape([[-5, -14], [-15, -7], [-15, 8], [-7, 9], [-2, -6]], 1.7, C.ochre, { dx: 0, dy: 0, k: 1 });
            },
            0.42,
          );
        });
        shape(
          [[-95, -23], [-60, -9], [0, -5], [56, -9], [94, -27], [80, 3], [46, 15], [-50, 15], [-82, 4]],
          2.4,
          C.ochre,
          { dx: 2, dy: 3, dbl: true },
        );
        ink([[-84, -9], [-50, 1], [0, 4], [50, 1], [84, -11]], 1.3);
        ink([[-68, 6], [0, 11], [64, 5]], 1, { a: 0.7 });
        [58, 68].forEach((x) =>
          ink([[x, -14], [x + 1, -4]], 5, { blunt: true, c: FEATHER, j: 0.3 }),
        ); // paws
        const l: Point = [4, -14],
          h: Point = [l[0] - 2 + hx * 15, l[1] - 15 + hy * 5.5],
          q: Point = [l[0] + (l[0] - h[0]) * 2.1, l[1] + (l[1] - h[1]) * 2.1];
        ink([h, l, q], 2.8, { blunt: true, j: 0.4 });
        at(
          q[0],
          q[1],
          () =>
            shape([[-6, -6], [6, -6], [7, 13], [0, 17], [-7, 13]], 1.8, C.coral, { dx: 1, dy: 0 }),
          atan2(q[1] - l[1], q[0] - l[0]) - PI / 2,
        );
        dot(l[0], l[1] + 1, 3);
        const sx = 26 + sin(lean) * 29,
          sy = -4 - cos(lean) * 29;
        hose(sx, sy, h[0], h[1], 5, 3.7);
        dot(h[0], h[1], 3.6);
        if (pull > 0.35)
          for (let i = 0; i < 5; i++) {
            const a = PI + 0.5 + i * 0.53,
              r = 12 + pull * 12;
            ink(
              [[q[0] + cos(a) * r, 24 + sin(a) * r], [q[0] + cos(a) * (r + 7), 24 + sin(a) * (r + 7)]],
              1.8,
              { c: C.rain, a: pull },
            );
          }
      },
      sin(t * 1.9 + 0.6) * 0.026,
    );
  }

  function draw(t: number) {
    const y = WY + lanes.row,
      x = xl - 150 + wrap(L.row - xl + 150 + (t - OPENING) * 23, xr - xl + 330);
    pen.seed = 25500;
    for (let i = 0; i < 3; i++) {
      const w = 15 - i * 3 + sin(t * 3 + i * 2) * 3;
      ink(
        [[x + 113 - w, y + 9 + i * 8], [x + 113, y + 7 + i * 8], [x + 113 + w, y + 10 + i * 8]],
        2.8,
        { c: C.yel, a: 0.85 - i * 0.2 },
      );
    }
    at(x, y, () => rowers(t));
    pen.seed = 26500;
    for (let i = 0; i < 5; i++)
      ink(
        [
          [x - 92 + i * 38, y + 13 + (i % 2) * 5], [x - 74 + i * 38, y + 17 + (i % 2) * 5],
          [x - 58 + i * 38, y + 12 + (i % 2) * 5],
        ],
        2,
        { c: C.rain, a: 0.8 },
      );
  }

  return { draw };
};
