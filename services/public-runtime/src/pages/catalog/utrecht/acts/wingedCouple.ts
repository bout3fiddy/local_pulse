/** Two people on the wharf who can no longer feel the floor. */
import { createFigures } from '@/lib/ink/figures';
import { FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval } from '@/lib/ink/pen';
import type { Act } from './types';

const { sin, PI } = Math;

export const wingedCouple: Act = (pen, stage) => {
  const { ink, shape, dot, at, palette: C } = pen;
  const { plan: L, anchors } = stage;
  const { wharfY: WY } = anchors;
  const { hose, shoe, head, locks } = createFigures(pen);

  function wing(k: number, f: number) {
    at(
      0,
      0,
      () => {
        shape(
          [[2, 2], [-8, -8], [-22, -17], [-31, -15], [-25, -9], [-28, -4], [-20, -2], [-20, 4], [-8, 6]],
          1.7,
          null,
          { fill: FEATHER, j: 0.4 },
        );
        ink([[-7, 0], [-21, -4]], 1.2, { c: PUPIL });
        ink([[-8, -4], [-24, -10]], 1.2, { c: PUPIL });
      },
      f,
      k,
    );
  }

  function draw(t: number) {
    pen.seed = 8000;
    const [a, b] = L.pair,
      beat = t * PI * 2,
      fa = 13 + sin(beat * 0.5) * 7,
      fb = 13 + sin(beat * 0.5 + 0.9) * 7;
    [[a, fa], [b, fb]].forEach(([x, f]) => {
      [0, 5].forEach((d) =>
        ink([[x - 14 + d + f * 0.4, WY - 2 + d * 0.8], [x + 14 - d - f * 0.4, WY - 2 + d * 0.8]], 1.7, { a: 0.75 }),
      );
    });
    const dangle = (x: number, hy: number, c?: string) =>
      [-1, 1].forEach((s) => {
        const q = sin(beat + s) * 6;
        hose(x + s * 4, hy, x + s * 7 + q, hy + 25, s * 4, 3.9);
        shoe(x + s * 7 + q, hy + 27, 0.5 + q * 0.03, 0.95, c);
      });
    at(a, WY - fa, () => {
      // tall one, dress, magnificent bun
      at(-6, -56, () => wing(1.3, sin(t * 17) * 0.45 + 0.15));
      dangle(0, -28, C.yel);
      shape(
        [[-17, -22], [-10, -42], [-6, -67], [7, -67], [11, -42], [20, -24], [8, -20], [0, -25], [-8, -19]],
        2.1,
        C.coral,
        { dx: 2 },
      );
      [[-6, -34], [3, -40], [9, -30], [0, -53]].forEach(([x, y]) => dot(x, y, 1.6));
      hose(-5, -61, -20, -84 + sin(beat) * 3, -7, 3.5);
      dot(-20, -86 + sin(beat) * 3, 3.4);
      at(0, -67, () => {
        locks(-10, -20, 6, 2.0, 3.6, 19, 91, t, 2);
        head(0.96, { nose: 'hook', skin: 2, tilt: -0.14 + sin(beat * 0.5) * 0.08, shut: true, brow: 3 });
        at(
          0,
          0,
          () => {
            shape([[-19, -18], [-17, -36], [-4, -45], [9, -41], [2, -36], [-9, -30]], 1.8, C.ochre);
            shape(oval(-10, -53, 12, 11, 8), 1.9, C.ochre, { j: 1.6 });
            ink([[-17, -54], [-9, -58], [-3, -51], [-11, -48]], 1.4);
          },
          -0.14 + sin(beat * 0.5) * 0.08,
        );
      });
    });
    at(b, WY - fb, () => {
      // short round one, beard, facing back
      at(8, -40, () => at(0, 0, () => wing(1.2, sin(t * 17 + 1) * 0.45 + 0.15), 0, -1, 1));
      dangle(0, -22);
      shape([[-17, -20], [-19, -38], [-9, -53], [9, -53], [19, -37], [16, -20], [0, -15]], 2.1, C.teal, { dx: -3 });
      [-41, -33, -25].forEach((y) =>
        ink([[-17, y], [0, y + 3], [17, y]], 1.2, { a: 0.8 }),
      );
      hose(15, -44, 26, -66 - sin(beat) * 3, 7, 3.5);
      dot(26, -68 - sin(beat) * 3, 3.4);
      at(
        0,
        -52,
        () => {
          locks(-3, -26, 9, 3.0, 5.3, 26, 131, t, 2.2);
          head(0.96, { nose: 'bulb', skin: 4, tilt: -0.16, open: sin(beat * 0.5) > 0, brow: 3 });
          for (let i = 0; i < 6; i++)
            ink(
              [[13 - i * 4.4, -1 + (i ? 3 : 0)], [12 - i * 4, 9 + (i % 3) * 2], [14 - i * 4, 15 - i]],
              2.2,
              { j: 0.4 },
            );
        },
        0,
        -1,
        1,
      );
    });
    const hx1 = a + 8,
      hx2 = b - 14;
    ink([[hx1, WY - fa - 57], [(hx1 + hx2) / 2, WY - (fa + fb) / 2 - 40], [hx2, WY - fb - 43]], 3.6, { blunt: true });
  }

  return { draw };
};
