/** The cat on the railing: swats a stray note out of the air, and melts when somebody pets it. */
import { cat as drawCat } from '@/lib/ink/critters';
import { createFigures } from '@/lib/ink/figures';
import { clamp, ease, lerp, pop, wrap } from '@/lib/ink/math';
import type { Point } from '@/lib/ink/pen';
import { phase } from '../timeline';
import type { Act } from './types';

const { sin, cos, abs, PI } = Math;

/** One note comes by this often, in seconds. */
const LOOP = 6.5;
/** How long a purr takes to float away. */
const PURR = 2.1;

export const cat: Act = (pen, stage) => {
  const { ink, at, palette: C } = pen;
  const { cellarDoor, bridgeRailingCat } = stage.anchors;
  const { glyph } = createFigures(pen);
  const [x, y] = bridgeRailingCat;

  /** One note leaves the cellar with ideas of its own. It does not dare to interrupt the petting. */
  function note(t: number, u: number, bliss: number) {
    const from: Point = [cellarDoor[0] + 20, cellarDoor[1] - 74],
      to: Point = [x - 42, y - 58],
      v = phase(u, 0.62),
      w = phase(u, 0.3, 0.7);
    const nx = lerp(from[0], to[0], ease(v)) + (w ? -w * 70 : sin(u * 26) * 6),
      ny = lerp(from[1], to[1], v) + sin(v * PI) * -26 - w * 74 + w * w * 20;
    pen.seed = 28000;
    pen.alpha = clamp(u * 10) * (1 - ease((w - 0.6) / 0.4)) * (1 - bliss);
    at(nx, ny, () => glyph(1, C.coral), sin(t * 3) * 0.2 - w * 7, 1.12);
    if (w > 0 && w < 0.3)
      at(to[0] + 6, to[1], () => {
        for (let i = 0; i < 5; i++) {
          const a = i * 1.26,
            r = 8 + w * 60;
          ink([[cos(a) * r, sin(a) * r], [cos(a) * (r + 7), sin(a) * (r + 7)]], 2.1, { c: C.light ? C.ochre : C.yel });
        }
      });
    pen.alpha = 1;
  }

  /** Hearts, and the squiggle that is the sound of a purr. */
  function purrs(t: number, bliss: number) {
    for (let i = 0; i < 4; i++) {
      const u = wrap(t / PURR + i / 4, 1),
        heart = i % 2 === 0;
      pen.seed = 28500 + i * 20;
      pen.alpha = bliss * (1 - ease((u - 0.6) / 0.4));
      at(
        x - 6 + (heart ? -1 : 1) * (6 + u * 24) + sin(u * 9 + i) * 5,
        y - 72 - u * 62,
        () => glyph(heart ? 4 : 3, heart ? C.coral : C.rain),
        sin(t * 3 + i * 2) * 0.22,
        pop(u * 5) * (heart ? 1 : 0.8),
      );
    }
    pen.alpha = 1;
  }

  return {
    draw(t, { pettingCat: bliss, petStroke, bikeX }) {
      const u = wrap(t, LOOP) / LOOP,
        swat = clamp(1 - abs(u - 0.66) / 0.13) * (1 - bliss),
        breeze = clamp(1 - abs(bikeX - x) / 80),
        look = lerp(-0.12, 0.14, clamp(u * 1.4)) + breeze * 0.2;
      pen.seed = 27000;
      // pushes back up into the hand
      const stretch = 1 + bliss * (0.05 - petStroke * 0.08);
      at(
        x,
        y,
        () => drawCat(pen, t, swat, lerp(look, 0.16 - petStroke * 0.3, bliss), bliss),
        breeze * 0.06,
        2 - stretch,
        stretch,
      );
      note(t, u, bliss);
      if (bliss > 0) purrs(t, bliss);
    },
  };
};
