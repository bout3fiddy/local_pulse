/** Small spot drawings for the quieter pages. No words in any of them. */
import { cat, duckling } from './critters';
import { createFigures } from './figures';
import { LANDMARKS } from './landmarks';
import { clamp } from './math';
import type { Pen } from './pen';

const { sin, cos, max, PI } = Math;

export interface Vignette {
  /** Size of the sheet, in drawing units. */
  width: number;
  height: number;
  /** Second that makes the best still. */
  rest: number;
  draw: (pen: Pen, t: number) => void;
}

/** Lost: somebody in a yellow raincoat paces up and down under a private raincloud. */
function raincoat(pen: Pen, t: number) {
  const { ink, at, palette: C } = pen;
  const { soggy, grump, drizzle } = createFigures(pen);
  const y = 268;
  const reach = 92;
  const phase = t * 0.32;
  const x = 170 + sin(phase) * reach;
  const f = cos(phase) >= 0 ? 1 : -1;
  // Turning round takes a moment: stop, look up, sigh, carry on.
  const stride = clamp(Math.abs(cos(phase)) * 3);
  const lag = 170 + sin(phase - 0.12) * reach;

  pen.seed = 95000;
  ink([[14, y + 3], [96, y + 5], [180, y + 2], [262, y + 5], [328, y + 3]], 2.2);
  ink([[x - 34, y + 9], [x - 8, y + 12], [x + 18, y + 10], [x + 36, y + 12]], 2.6, { c: C.rain, a: 0.8 });
  pen.seed = 95100;
  at(
    x,
    y,
    () =>
      soggy(
        t,
        stride < 1 ? PI : ((x - 170) * f * PI) / 20,
        stride < 1 ? { tilt: 0.2 - (1 - stride) * 0.44, ey: 2 - (1 - stride) * 4.4, brow: -3 + (1 - stride) * 5 } : {},
      ),
    0,
    f,
    1,
  );
  const cy = 46 + sin(t * 2.1) * 2.4;
  drizzle(t, { cx: lag, cy, y, f, ground: () => y });
  pen.seed = 95300;
  at(lag, cy, () => grump(t, 1), 0, 1.05);
}

/** Nothing on: an empty stage, a lonely microphone and a duckling who came anyway. */
function stage(pen: Pen, t: number) {
  const { g, ink, shape, blot, at, scribble, palette: C } = pen;
  pen.seed = 96000;
  // the spotlight is still on
  g.save();
  g.globalAlpha = C.light ? 0.5 : 0.24;
  g.fillStyle = C.yel;
  pen.trace([[126, 6], [140, 6], [202, 134], [82, 134]]);
  g.fill();
  g.restore();
  shape([[116, 0], [150, 0], [145, 15], [121, 15]], 2, C.storm, { poly: true });
  // boards
  shape([[14, 136], [252, 134], [264, 150], [4, 152]], 2.2, C.ochre, { poly: true });
  shape([[4, 152], [264, 150], [262, 172], [6, 174]], 2.2, null, { poly: true });
  scribble([[4, 152], [264, 150], [262, 172], [6, 174]], C.coral, { gap: 7, w: 2 });
  [62, 118, 172, 216].forEach((x) => ink([[x, 137], [x + (x - 134) * 0.06, 150]], 1.1, { a: 0.7 }));
  // microphone
  pen.seed = 96200;
  ink([[128, 141], [142, 138], [156, 141]], 2.6);
  ink([[142, 139], [141, 100], [142, 70]], 2.4, { blunt: true });
  at(142, 64, () => {
    blot([[-6, -9], [0, -13], [7, -9], [6, 3], [2, 9], [-3, 9], [-7, 2]]);
    ink([[-5, -4], [6, -5]], 1.2, { c: C.paper, j: 0.2 });
    ink([[-5, 1], [5, 0]], 1.2, { c: C.paper, j: 0.2 });
  }, 0.5 + sin(t * 0.9) * 0.05);
  // the audience: waddles up, tilts its head, waits
  pen.seed = 96400;
  const step = 58 + sin(t * 0.4) * 22;
  const curious = max(0, sin(t * 0.4 - 0.5));
  at(step, 135, () => duckling(pen, t * 0.6, 0), -0.16 * curious, 1.05);
}

/** The cyclist from the bridge, dog in the basket, riding along the horizon. */
function bike(pen: Pen, t: number) {
  pen.seed = 97000;
  pen.at(166, 200, () => createFigures(pen).cyclist(t, t * 105, 0, false));
}

/** A tear-off calendar that is pleased with today. */
function calendar(pen: Pen, t: number) {
  const { ink, shape, blot, dot, palette: C } = pen;
  pen.seed = 98000;
  shape([[5, 11], [46, 9], [48, 48], [6, 50]], 2, null, { poly: true });
  shape([[5, 11], [46, 9], [47, 20], [5, 22]], 1.8, C.coral, { poly: true, dx: 1, dy: 0.5 });
  [16, 35].forEach((x) => ink([[x, 5], [x - 1, 10], [x, 15]], 2.6, { blunt: true, j: 0.3 }));
  blot([[30, 38], [37, 36], [42, 39], [41, 46], [33, 47], [29, 44]], C.yel);
  const wink = t % 4 < 0.2;
  [17, 27].forEach((x) => (wink ? ink([[x - 2, 30], [x + 2, 30]], 1.6, { j: 0.1 }) : dot(x, 30, 1.8)));
  ink([[16, 36], [21, 40], [27, 35]], 1.8, { j: 0.3 });
}

/** Somebody is already playing. */
function notes(pen: Pen, t: number) {
  const { at, palette: C } = pen;
  const { glyph } = createFigures(pen);
  const sway = (i: number) => sin(t * 2.2 + i * 1.7);
  pen.seed = 99000;
  at(20, 40 + sway(0) * 2, () => glyph(1, C.coral), -0.12 + sway(1) * 0.08);
  at(52, 24 + sway(2) * 2, () => glyph(2, C.yel), sway(3) * 0.16, 0.9);
  at(76, 42 + sway(4) * 2, () => glyph(0, C.ink), 0.14 + sway(5) * 0.08, 0.92);
}

/** The evening shift: somebody left the light on. */
function lamp(pen: Pen) {
  const { ink, shape, palette: C } = pen;
  pen.seed = 101200;
  shape([[17, 6], [34, 5], [44, 27], [7, 28]], 3, C.yel, { poly: true, dx: 1, dy: 1, k: 1, r: 0.6, j: 0.6 });
  ink([[25, 28], [26, 46]], 3.4, { blunt: true, j: 0.4 });
  ink([[14, 48], [26, 45], [38, 48]], 3.6, { j: 0.4 });
  ink([[36, 29], [36, 37]], 2.2, { j: 0.3 });
}

/** The late shift. */
function crescent(pen: Pen) {
  const { shape, dot, palette: C } = pen;
  pen.seed = 101300;
  shape(
    [[31, 5], [16, 8], [7, 21], [9, 36], [21, 46], [36, 43], [44, 33], [33, 33], [25, 25], [24, 14]],
    3,
    C.yel,
    { dx: 1, dy: 1, k: 0.98, r: 0.6, j: 0.6 },
  );
  dot(41, 14, 2.8);
}

/** Keeps an eye on the calendar. The tail hangs down behind it, out of sight. */
function perch(pen: Pen, t: number) {
  pen.seed = 101400;
  pen.at(42, 65, () => cat(pen, t * 0.6, 0, -0.06 + sin(t * 0.35) * 0.1));
}

export const VIGNETTES = {
  ...LANDMARKS,
  raincoat: { width: 340, height: 284, rest: 1.2, draw: raincoat },
  stage: { width: 268, height: 178, rest: 3, draw: stage },
  bike: { width: 262, height: 204, rest: 9, draw: bike },
  calendar: { width: 54, height: 54, rest: 1, draw: calendar },
  notes: { width: 94, height: 56, rest: 0.4, draw: notes },
  lamp: { width: 52, height: 52, rest: 0, draw: lamp },
  crescent: { width: 52, height: 52, rest: 0, draw: crescent },
  perch: { width: 76, height: 66, rest: 0, draw: perch },
} satisfies Record<string, Vignette>;

export type VignetteName = keyof typeof VIGNETTES;
