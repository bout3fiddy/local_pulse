/** Cellar light, moonlight and glints on the water. */
import { rnd, wrap } from '@/lib/ink/math';
import type { Act } from './types';

const { sin, abs, min, floor } = Math;

export const canalLight: Act = (pen, stage) => {
  const { ink, palette: C } = pen;
  const { plan: L, anchors, xl, xr, yb } = stage;
  const { wharfY: WY, waterY } = anchors;

  function draw(t: number) {
    pen.seed = 32000;
    const y = waterY + 4,
      D = yb - WY,
      rows = min(15, floor((D - 28) / 9.4));
    for (let i = 0; i < rows; i++) {
      const v = i / rows,
        w = (60 - v * 34) * (0.75 + 0.25 * sin(t * 2.4 + i * 1.9)),
        x = L.door + sin(t * 1.7 + i * 1.3) * (4 + min(i, 8) * 1.6),
        Y = y + 4 + i * 9.4;
      ink(
        [[x - w, Y], [x - w * 0.4, Y + 2.6], [x + w * 0.2, Y - 2], [x + w, Y + 1]],
        4.6 - v * 2.4,
        { c: C.yel, a: 0.95 - v * 0.6 },
      );
    }
    pen.seed = 32500;
    for (let i = 0; i < 6; i++) {
      const w = 15 * (0.7 + 0.3 * sin(t * 2 + i * 2.3)),
        x = L.moon[0] + sin(t * 1.3 + i * 1.7) * 6,
        Y = y + 16 + i * 11;
      ink([[x - w, Y], [x, Y + 2], [x + w, Y]], 2.8, { c: C.yel, a: 0.6 - i * 0.06 });
    } // the moon, in pieces
    const S = xr - xl + 80,
      n = Math.round((S * (D - 26)) / 5600); // glints, drifting off one side and back on the other
    for (let i = 0; i < n; i++) {
      pen.seed = 33000 + i * 4;
      const v = (i * 0.618034 + 0.13) % 1,
        s = xl - 40 + wrap(((i + rnd(i + 200) * 0.7) / n) * S + t * (4 + v * 7), S),
        Y = y + 5 + v * (D - 36),
        l = 13 + v * 11 + rnd(i + 40) * 10,
        a = 0.5 + 0.5 * sin(t * 1.3 + i * 2);
      if (abs(s - L.door) < 60 && v < 0.7) continue;
      ink(
        [[s - l, Y], [s - l * 0.5, Y - 3.4], [s, Y], [s + l * 0.5, Y - 3], [s + l, Y + 0.5]],
        1.7,
        { a: 0.25 + a * 0.6, c: i % 3 ? C.ink : C.rain },
      );
    }
  }

  return { draw };
};
