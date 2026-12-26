/** The tune that leaks out of the cellar, one note every half second. */
import { createFigures } from '@/lib/ink/figures';
import { clamp, pop, rnd } from '@/lib/ink/math';
import type { Act } from './types';

const { sin, floor } = Math;

const TUNE = [0, 3, 2, 1, 0, 2, 3, 1];

export const music: Act = (pen, stage) => {
  const { at, palette: C } = pen;
  const { plan: L, anchors } = stage;
  const { wharfY: WY } = anchors;
  const { glyph } = createFigures(pen);

  function draw(t: number) {
    const life = 3.6,
      step = 0.5,
      now = floor(t / step);
    for (let i = now; i > now - life / step; i--) {
      const u = (t - i * step) / life,
        r = rnd(i + 5),
        side = i % 2 ? 1 : -1;
      if (u < 0 || u > 1) continue;
      const x = L.door + side * (6 + (50 + r * 62) * u ** 0.8) + sin(u * 9 + r * 6) * 9,
        y = WY - 70 - u * (170 + rnd(i) * 60);
      pen.seed = 40000 + (((i % 64) + 64) % 64) * 12;
      pen.alpha = clamp((1 - u) * 3.2);
      const hues = [C.ink, C.coral, C.yel, C.ink, C.yel, C.coral];
      let k = TUNE[((i % 8) + 8) % 8],
        c = hues[((i % 6) + 6) % 6];
      if (c === C.yel && k !== 2 && C.light) c = C.teal;
      at(x, y, () => glyph(k, c), sin(t * 3 + i) * 0.3, pop(u * 6) * 1.02);
      pen.alpha = 1;
    }
  }

  return { draw };
};
