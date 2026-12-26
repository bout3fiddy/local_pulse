/** Light and dancing heads in the cellar, breathing with the beat. */
import { TAU, wrap } from '@/lib/ink/math';
import { PUPIL } from '@/lib/ink/palette';
import { oval, type Pen } from '@/lib/ink/pen';
import type { Stage } from '../stage';
import type { Act } from './types';

const { sin, cos, abs, PI, exp } = Math;

/** Draw something clipped to the doorway, for whoever goes in. */
export function throughDoor(pen: Pen, stage: Stage, fn: () => void) {
  pen.g.save();
  pen.trace(stage.doorway(-1));
  pen.g.clip();
  fn();
  pen.g.restore();
}

export const cellarDoor: Act = (pen, stage) => {
  const { ink, blot, palette: C } = pen;
  const { plan: L, anchors } = stage;
  const { wharfY: WY } = anchors;

  function draw(t: number) {
    const b = exp(-wrap(t, 0.5) * 6);
    pen.seed = 30000;
    throughDoor(pen, stage, () => {
      [[-24, 0, 7], [-6, 1, 9], [15, 2, 7.5], [31, 3, 8]].forEach(([dx, i, r]) => {
        const y = WY - 24 - abs(sin(t * TAU * 0.5 + i * 1.4)) * 7 - (i % 2) * 6;
        blot(oval(L.door + dx, y, r, r * 1.15, 8), PUPIL, 0.8);
        blot(
          [
            [L.door + dx - r * 1.5, WY + 3], [L.door + dx - r, y + r + 2], [L.door + dx + r, y + r + 2],
            [L.door + dx + r * 1.5, WY + 3],
          ],
          PUPIL,
          0.8,
        );
        if (i === 1) {
          ink(
            [[L.door + dx + 7, y + 14], [L.door + dx + 14, y - 4], [L.door + dx + 10, y - 20]],
            4,
            { c: PUPIL, a: 0.8, blunt: true },
          );
        }
      });
    });
    const rays = C.light ? C.ochre : C.yel;
    for (let i = 0; i < 7; i++) {
      const a = PI + 0.42 + i * 0.38,
        r = 62 + b * 7;
      ink(
        [
          [L.door + cos(a) * r, WY - 58 + sin(a) * r],
          [L.door + cos(a) * (r + 7 + b * 9), WY - 58 + sin(a) * (r + 7 + b * 9)],
        ],
        2.2,
        { c: rays, a: 0.4 + b * 0.6 },
      );
    }
  }

  return { draw };
};
