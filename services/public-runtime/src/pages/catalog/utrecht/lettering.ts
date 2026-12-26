/**
 * One handwriting for the whole hero: every letter is a few pen strokes, inked by the same
 * wobbly pen as the cast, and written or un-written by the scroll position.
 */
import { clamp, ease, rnd, wrap } from '@/lib/ink/math';
import { smooth, type Pen, type Stroke } from '@/lib/ink/pen';
import type { Stage } from './stage';

const { sin, cos, min, max, exp } = Math;

const arch: Stroke = [
    [1.1, -6], [3.8, -9.8], [7.4, -8.6], [7.8, -4], [8.3, 0],
  ],
  bowl: Stroke = [[8, -8.6], [4.6, -10], [1.2, -7], [1, -2.8], [3.6, 0], [7, -2.4], [8.3, -7]];
/** [advance, ...strokes]. Baseline at 0, x-height 10, ascenders 17. */
const HAND: Record<string, [number, ...Stroke[]]> = {
  a: [10, bowl, [[8.4, -10], [8.1, -4], [9.2, 0]]],
  b: [
    9.4,
    [[1.2, -17], [0.9, -8], [1.2, -0.2]],
    [[1.2, -6.6], [4.4, -10], [8.3, -7.6], [8.2, -2.8], [4.8, 0.1], [1.2, -1.8]],
  ],
  c: [8.6, [[7.6, -8.4], [4.8, -10.2], [1.5, -7.6], [0.8, -3.8], [3.2, -0.2], [7.8, -1.6]]],
  d: [10, bowl, [[8.5, -17], [8.1, -7], [9, 0]]],
  e: [9, [[1.2, -5], [5, -5.3], [8, -6.4], [6.6, -9.6], [3.4, -9.8], [1, -6.4], [1.4, -2], [4.4, 0.1], [8.2, -1.8]]],
  h: [9.4, [[1.2, -17], [0.8, -8], [1.2, 0]], arch],
  i: [3, [[1, -9.6], [0.9, -4], [1.3, 0]], [[0.8, -14.2], [1.5, -13]]],
  k: [8.2, [[1.1, -17], [0.8, -8], [1.2, 0]], [[7, -9.8], [4, -6.4], [1.2, -4.6]], [[2.8, -5.6], [5, -2.6], [7.9, 0]]],
  l: [3, [[1.3, -17], [0.7, -8], [1.3, 0]]],
  m: [
    13.4,
    [[1.1, -10], [0.9, -5], [1.2, 0]],
    [[1.1, -6], [3.4, -9.8], [6, -8.6], [6.3, -4], [6.4, 0]],
    [[6.3, -6], [8.6, -9.8], [11.4, -8.6], [11.7, -4], [12.2, 0]],
  ],
  n: [9.4, [[1.1, -10], [0.9, -5], [1.2, 0]], arch],
  o: [9.2, [[5, -10], [1.6, -8.2], [0.7, -3.8], [3, -0.1], [7, -0.9], [8.6, -5], [7.2, -9], [4, -10.2]]],
  p: [9.4, [[1.2, -10], [0.9, -2], [1.1, 6]], [[1.2, -7.4], [4.2, -10.2], [8, -8], [8.2, -3], [5, 0], [1.4, -2]]],
  r: [6.4, [[1, -10], [0.9, -5], [1.2, 0]], [[1.1, -6], [3, -9.2], [6.2, -9.7]]],
  s: [7.8, [[7, -8.7], [4, -10.2], [1.2, -8], [3.4, -5.5], [6.6, -3.9], [6.4, -1], [3.4, 0.2], [0.4, -1.5]]],
  t: [6.6, [[2.8, -14.5], [2.4, -6], [3.2, -0.9], [6.2, -0.7]], [[0, -9.8], [3, -10.1], [6.2, -10.5]]],
  u: [10, [[1, -10], [0.8, -4], [2.8, -0.1], [6, -1.2], [8.1, -5]], [[8.3, -10.2], [8, -4], [9, 0]]],
  v: [8.6, [[0.4, -10], [2.2, -4.8], [4.3, 0]], [[4.1, 0], [6, -5], [8.2, -10.2]]],
  w: [
    12.4,
    [[0.3, -10], [1.6, -4.8], [3.4, 0]],
    [[3.2, 0], [4.7, -4], [6, -7.8]],
    [[6, -7.8], [7.2, -3.8], [9, 0]],
    [[8.8, 0], [10.5, -5], [12, -10.2]],
  ],
  y: [8.6, [[0.6, -10], [2, -4.6], [4.8, -1.6]], [[8.3, -10.2], [5.8, -2.8], [3, 3.8], [0, 5.4]]],
  D: [
    12.6,
    [[1.4, -16], [0.9, -8], [1.4, 0]],
    [[0, -15.8], [6, -16], [11.4, -11.8], [11.4, -5], [7, -0.5], [0.4, 0.2]],
  ],
  P: [
    11.4,
    [[2.4, -16.2], [1.9, -8], [2.4, 0.2]],
    [[2.3, -15.9], [6, -17], [10.8, -14.6], [10.4, -9.6], [6.4, -7.2], [2.2, -7.2]],
  ],
  S: [10.4, [[9, -14.2], [5.4, -16.8], [1.2, -14], [2.8, -9.8], [8, -7.4], [9.2, -3], [5, 0.2], [0.2, -2.2]]],
  "'": [2.6, [[1.2, -17], [0.6, -13]]],
  ',': [3, [[1.5, -1.2], [1.2, 1.2], [0, 3.4]]],
  '-': [5.4, [[0.4, -5.2], [4.6, -5.7]]],
  ' ': [4.6],
};

const TRACK = 1.5;
const NAME = 'localPulse';
const TAGLINE = "Discover your city's pulse";
const SMALL_PRINT_WIDE = ['Sub-cultural events, workshops, communities and more'];
const SMALL_PRINT_TALL = ['Sub-cultural events, workshops,', 'communities and more'];
/** "Pulse" is the bold half of the wordmark. */
const NAME_WEIGHTS = [...NAME].map((_, i) => (i < 5 ? 1.75 : 2.55));
/** Half the moon's height, and the gap the lettering keeps from it, in drawing units. */
const MOON_RADIUS = 26;
const MOON_CLEARANCE = 30;

type Weight = number | number[];
const weightAt = (w: Weight, i: number) => (typeof w === 'number' ? w : w[i]);
const extra = (weight: number) => max(0, weight - 1.5);
const span = (str: string, w: Weight = 1.5) =>
  [...str].reduce((sum, ch, i) => sum + HAND[ch][0] + TRACK + extra(weightAt(w, i)), 0);
const part = (d: Stroke, u: number) => (u >= 1 ? d : d.slice(0, max(2, Math.ceil(d.length * u))));

/** The pulse: one flat line that suddenly has somewhere to be. */
const BEAT: Stroke = [
  [0, 0], [0.45, 0.02], [0.478, -0.24], [0.505, 0.03], [0.525, 0.12], [0.556, -0.86], [0.594, 1], [0.622, -0.5],
  [0.645, 0.05], [0.7, 0.02], [0.722, -0.28], [0.746, 0.04], [1, -0.03],
];

/** Where the words go: always in the spare sky, on the same left margin as the catalog below. */
export function typeset({ plan, width, scale, lift, xl, yt }: Stage) {
  const wide = plan.bridge;
  const top = yt - lift / scale;
  const pad = width > 1200 ? (width - 1200) / 2 + 24 : width > 720 ? 24 : 18;
  const x = xl + pad / scale;
  const room = (wide ? 135 : 130) - top;
  const lines = wide ? SMALL_PRINT_WIDE : SMALL_PRINT_TALL;
  const fit = min(width - pad * 2, 900) / scale;

  const nameSize = min(room * (wide ? 0.0245 : 0.0235), fit / span(NAME, NAME_WEIGHTS));
  const nameY = top + room * (wide ? 0.1 : 0.12) + 17 * nameSize;
  const long = span(NAME, NAME_WEIGHTS) * nameSize - 2 * nameSize;

  // On the wide page the small lines stop short of the tower; on the tall one the last lines stop short of the moon.
  const beforeMoon = plan.moon[0] - MOON_CLEARANCE - x;
  const small = min(long, wide ? plan.dom - 24 * plan.domk - x : beforeMoon);
  const moonTop = plan.moon[1] + yt * 0.35 - MOON_RADIUS;

  // On tablets the pulse runs level with the top of the moon, so it stops short as well.
  const pulseY = nameY + room * 0.105;
  const pulseWeight = nameSize * 0.8;
  const pulseLength = pulseY + pulseWeight + 12 > moonTop ? min(long, beforeMoon) : long;

  // Is the moon in the way of the first line too?
  const level = pulseY + room * 0.062 + 40 > moonTop;
  const tagSize = min(room * 0.0088, (wide || level ? small : long) / span(TAGLINE));
  const tagY = pulseY + room * (wide ? 0.082 : 0.062) + tagSize * 17;
  const smallSize = min(max(room * 0.0054, 0.98 / scale), small / span(lines[0]));
  const smallY = tagY + room * 0.035 + tagSize * 3 + smallSize * 17;
  const smallPrint = lines.map((text, i) => ({ text, y: smallY + i * smallSize * 25 }));

  return {
    x,
    nameSize,
    nameY,
    pulseY,
    pulseLength,
    pulseWeight,
    pulseHeight: room * 0.074,
    tagSize,
    tagY,
    smallSize,
    smallPrint,
    /** Pixels from the top of the sheet to the bottom of the last line. */
    bottom: (smallPrint[smallPrint.length - 1].y + 6 * smallSize - top) * scale,
  };
}

export function createLettering(pen: Pen, stage: Stage) {
  const { ink, dot, palette: C } = pen;
  const T = typeset(stage);

  /** Write a line, `u` of it on the page so far. Paper goes down first so words sit in front of the scene. */
  function write(str: string, x: number, y: number, z: number, w: Weight, u: number, s0: number) {
    if (u <= 0) return;
    const n = str.length;
    for (const under of [true, false]) {
      let X = x;
      [...str].forEach((ch, i) => {
        const [adv, ...strokes] = HAND[ch];
        const v = clamp((u * (n + 3) - i) / 4);
        const r = (rnd(s0 + i) - 0.5) * 0.09;
        const k = z * (0.97 + rnd(s0 + i + 50) * 0.07);
        const dy = (rnd(s0 + i + 90) - 0.5) * z * 0.9;
        const weight = weightAt(w, i);
        if (v > 0) {
          strokes.forEach((q, j) => {
            const f = clamp(v * strokes.length - j);
            if (f <= 0) return;
            pen.seed = 70000 + s0 * 40 + i * 9 + j;
            const placed = q.map(([a, b]): [number, number] => [
              X + (a * cos(r) - b * sin(r)) * k,
              y + dy + (a * sin(r) + b * cos(r)) * k,
            ]);
            const d = part(smooth(placed), f);
            const lw = weight * z + (under ? 9 : 0);
            const c = under ? C.paper : C.ink;
            ink(d, lw / pen.heft, { raw: true, blunt: true, even: true, j: under ? 0 : min(0.9, z * 0.2), c });
            if (z > 3) [d[0], d[d.length - 1]].forEach(([a, b]) => dot(a, b, lw * 0.47, c));
          });
        }
        X += (adv + TRACK + extra(weight)) * z;
      });
    }
  }

  function pulse(amp: number, u: number) {
    if (u <= 0) return;
    const w = T.pulseWeight;
    const line = smooth(BEAT.map(([a, b]) => [T.x + a * T.pulseLength, T.pulseY + b * amp]), false, true);
    const q = part(line, u);
    ink(q, (w + 9) / pen.heft, { raw: true, blunt: true, j: 0, c: C.paper });
    pen.seed = 79000;
    ink(q, w / pen.heft, { raw: true, blunt: true, even: true, j: 0.8, c: C.yel });
    [q[0], q[q.length - 1]].forEach(([a, b]) => dot(a, b, w * 0.47, C.yel));
    // On white paper yellow needs a pen line to hold it.
    if (C.light) ink(q, (w * 0.3) / pen.heft, { raw: true, j: 1.5 });
  }

  /** `seen` is 0..1 through the scroll: name, pulse, tagline, small print. */
  function title(t: number, seen: number) {
    if (seen <= 0.1) return;
    const during = (a: number, b: number) => clamp((seen - a) / (b - a));
    write(NAME, T.x, T.nameY, T.nameSize, NAME_WEIGHTS, during(0.1, 0.38), 1);
    pulse(T.pulseHeight * (0.86 + 0.3 * exp(-wrap(t, 1) * 5)), ease(during(0.32, 0.48)));
    write(TAGLINE, T.x, T.tagY, T.tagSize, 1.6, during(0.4, 0.52), 3);
    T.smallPrint.forEach(({ text, y }, i) =>
      write(text, T.x, y, T.smallSize, 1.45, during(0.47 + i * 0.04, 0.55 + i * 0.03), 5 + i * 2),
    );
  }

  return { title, titleBottom: T.bottom };
}
