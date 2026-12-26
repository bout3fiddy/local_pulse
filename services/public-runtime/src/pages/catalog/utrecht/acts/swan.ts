/** A swan, unimpressed. */
import { wrap } from '@/lib/ink/math';
import { FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval, type Stroke } from '@/lib/ink/pen';
import { OPENING } from '../timeline';
import type { Act } from './types';

const { sin } = Math;

export const swan: Act = (pen, stage) => {
  const { ink, shape, blot, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl, xr, lanes } = stage;
  const { wharfY: WY } = anchors;

  function swan(t: number) {
    at(0, sin(t * 1.6) * 1.4, () => {
      const s = sin(t * 0.9) * 3;
      const n: Stroke = [[17, -7], [31, -20], [25, -37], [15 + s * 0.4, -51], [23 + s, -64], [33 + s, -62]];
      ink(n, 11.5, { blunt: true, j: 0.4 });
      ink(n, 7.4, { blunt: true, j: 0.4, c: FEATHER });
      shape(
        [[-35, -8], [-50, -27], [-31, -23], [-12, -29], [10, -23], [27, -9], [18, 5], [-19, 6]],
        2.1,
        null,
        { fill: FEATHER },
      );
      ink([[-37, -17], [-20, -8], [2, -9], [12, -17]], 1.6, { c: PUPIL });
      ink([[-30, -10], [-14, -2], [2, -3]], 1.4, { c: PUPIL });
      ink([[-32, -21], [-14, -17], [2, -18]], 1.2, { c: PUPIL, a: 0.7 });
      shape(oval(31 + s, -63, 8, 6.8, 8), 1.7, null, { fill: FEATHER });
      shape([[37 + s, -67], [53 + s, -59], [38 + s, -57]], 1.5, C.coral, { dx: 0, dy: 0, k: 1 });
      blot(oval(38 + s, -64, 2.6, 3.4, 6), PUPIL);
      dot(32 + s, -64, 1.7, PUPIL);
    });
    ink([[-42, 7], [-20, 10], [4, 7], [26, 10], [40, 8]], 1.8, { c: C.rain, a: 0.85 });
    for (let i = 1; i < 4; i++)
      ink([[-42 - i * 15, 6 + i * 2], [-50 - i * 17, 8 + i * 2.6]], 1.5, { c: C.rain, a: 0.8 - i * 0.18 });
  }

  function draw(t: number) {
    pen.seed = 25000;
    at(
      xl - 80 + wrap(L.swan - xl + 80 + (t - OPENING) * 11, xr - xl + 170),
      WY + lanes.swan,
      () => swan(t),
      0,
      lanes.swanScale,
    );
  }

  return { draw };
};
