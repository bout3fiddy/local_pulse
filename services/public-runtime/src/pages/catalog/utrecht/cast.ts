/** Everybody who moves in the hero. The cyclist and the raincoat are in lib/ink/figures.ts. */
import { createFigures } from '@/lib/ink/figures';
import { clamp, lerp, pop, rnd, wrap } from '@/lib/ink/math';
import { EYE, FEATHER, PUPIL } from '@/lib/ink/palette';
import { oval, smooth, type Pen, type Point, type Stroke } from '@/lib/ink/pen';
import type { Stage } from './stage';

const { sin, cos, abs, max, floor, PI, atan2 } = Math;

/** Second of the loop that the first frame shows, so everybody is mid-gag on arrival. */
export const OPENING = 9;

const TUNE = [0, 3, 2, 1, 0, 2, 3, 1];

export interface BassistPose {
  bonk?: number;
}

export interface StrollerPose {
  idle?: boolean;
  skip?: boolean;
  lit?: boolean;
  lean?: number;
  hop?: number;
  think?: number;
  tilt?: number;
  ey?: number;
}

export function createCast(pen: Pen, stage: Stage) {
  const { ink, wash, shape, blot, dot, at, palette: C } = pen;
  const { plan: L, WY, xl, xr, yt, lanes } = stage;
  const { hose, shoe, head, locks, legs, pennant, cyclist, soggy, grump, drizzle, glyph } = createFigures(pen);

  // 2 — the bass player (mostly bass)
  function bass() {
    const r: Stroke = [
        [4, -44], [15, -39], [18, -28], [12, -17], [15, -8], [24, 6], [21, 24], [9, 32],
      ],
      l = r.map(([x, y]): Point => [-x, y]).reverse();
    shape([[-3.4, -40], [-2.6, -92], [3, -92], [3.6, -40]], 1.8, null, { poly: true, fill: C.ink });
    shape(r.concat(l), 2.3, C.ochre, { dx: 3, dy: -2, dbl: true });
    ink([[0, -92], [-3, -101], [5, -104], [7, -97], [2, -96]], 2.4);
    [-86, -79].forEach((y) =>
      ink([[-9, y], [9, y - 1]], 1.7),
    );
    ink([[-8, -4], [-11, 3], [-7, 10]], 1.7);
    ink([[8, -4], [11, 3], [7, 10]], 1.7);
    ink([[-7, 13], [7, 13]], 2.1);
    [-1.6, 1.6].forEach((x) =>
      ink([[x, -44], [x, 24]], 0.8, { j: 0.3 }),
    );
    ink([[-3, 26], [0, 18], [3, 26]], 2);
    ink([[0, 32], [0, 41]], 2);
  }
  function bassist(t: number, ph: number, o: BassistPose) {
    const bonk = o.bonk ?? 0,
      w = sin(ph) * 0.07,
      b = -abs(sin(ph)) * 4;
    at(
      0,
      b * 0.6,
      () => {
        at(-20, -56, bass, -0.2 - sin(ph - 0.7) * 0.11 + bonk, 1.16);
        legs(-30, ph, 15, 12, { w: 5, shoe: 1.1, c: C.coral });
        hose(5, -58, 24, -40 + sin(ph) * 9, 7, 3.8);
        dot(24, -40 + sin(ph) * 9, 3.6);
        shape([[-14, -24], [-13, -46], [-7, -64], [8, -64], [15, -45], [17, -24], [2, -20]], 2.2, C.teal, { dx: 3 });
        [-50, -40, -30].forEach((y) => dot(8, y, 1.7));
        ink([[-10, -58], [2, -48], [10, -32]], 2.6);
        at(3, -65, () => {
          locks(-11, -17, 6, 2.2, 3.7, 18, 41, t, 2);
          head(1.06, {
            nose: 'bulb',
            skin: 3,
            tilt: 0.1 + sin(ph) * 0.07,
            shut: bonk > 0.1 || t % 4.3 < 0.13,
            brow: bonk ? 5 : 1,
            open: bonk > 0.1,
          });
          at(
            0,
            0,
            () => {
              ink([[14, -11], [8, -5], [0, -5], [-5, -11]], 4.6, { j: 0.5 });
              ink([[14, -11], [20, -5], [26, -8]], 4, { j: 0.4 });
              shape([[-22, -34], [-24, -42], [-6, -51], [14, -47], [15, -39], [0, -37]], 2, C.coral);
              ink([[-5, -50], [-4, -58]], 2.4);
            },
            0.1 + sin(ph) * 0.07,
            1.06,
          );
        });
        hose(-3, -57, 13, -47, 6, 3.8);
        dot(13, -47, 3.4); // hand on the strap
      },
      w,
    );
  }

  // 4 — the curious passerby
  function stroller(t: number, ph: number, o: StrollerPose) {
    const sk = o.skip ? 1 : 0,
      hop = o.hop ?? 0,
      lean = o.lean ?? 0,
      think = o.think ?? 0,
      b = o.idle ? sin(t * 3) * 0.8 : -abs(sin(ph)) * (sk ? 15 : 3);
    at(0, b + hop, () => {
      if (o.idle) {
        [-6, 7].forEach((x, i) => {
          const tip = lean * 5 * i;
          hose(x * 0.6, -46, x + 2, -3 + max(0, -hop) * 0.3, -3, 4);
          shoe(x + 2, 0 - tip * 0.2, hop < -2 ? 0.5 : 0, 1.05, i ? C.yel : null);
        });
      } else legs(-46, ph, sk ? 21 : 17, sk ? 22 : 11, { w: 4, shoe: 1.05, c: C.yel });
      at(
        0,
        -44,
        () => {
          if (!o.idle || hop < -1) {
            hose(-4, -34, -22 + sin(ph) * 8, -22 - sk * 16, -8, 3.6);
          }
          shape([[-13, 4], [-10, -18], [-7, -40], [7, -41], [10, -20], [17, 3], [3, 7]], 2.1, C.coral, { dx: -3 });
          ink([[2, -38], [4, 4]], 1.3);
          [-28, -18, -8].forEach((y) => dot(8, y, 1.5));
          if (o.idle && !(hop < -1)) {
            const a = think;
            hose(4, -33, lerp(-12, 20, a), lerp(-12, -47, a), lerp(-9, -14, a), 3.6);
            dot(lerp(-12, 20, a), lerp(-12, -47, a), 3.2);
          } else {
            hose(5, -34, 25 - sin(ph) * 8, -34 - sk * 22, 9, 3.6);
            dot(25 - sin(ph) * 8, -34 - sk * 22, 3.2);
          }
          ink([[-1, -39], [2, -46], [3, -52]], 4.6, { blunt: true });
          shape([[-10, -41], [0, -46], [11, -42], [9, -36], [-8, -35]], 1.8, C.yel);
          pennant(-6, -39, 30 + sk * 14, 5, 8, t, 6, C.yel, sk ? 1 : -4);
          at(4, -50, () => {
            locks(-3, -26, 17, 2.4, 5.5, 32, 71, t, 2);
            head(1.06, {
              nose: 'ski',
              skin: 1,
              tilt: o.tilt || sin(ph) * 0.05,
              ex: 1.8,
              ey: o.ey ?? 0,
              brow: think * 3 + (o.lit ? 5 : 0),
              open: o.lit || o.skip,
              shut: t % 3.1 < 0.12 && !o.lit,
            });
          });
        },
        lean * 0.24 + sk * 0.06,
      );
    });
  }
  function idea(s: number, t: number) {
    // no words needed
    at(
      0,
      0,
      () => {
        for (let i = 0; i < 7; i++) {
          const a = PI + (i / 6) * PI + 0.0,
            r = 25 + sin(t * 9 + i * 2) * 2;
          ink(
            [[cos(a) * r, -20 + sin(a) * r], [cos(a) * (r + 10), -20 + sin(a) * (r + 10)]],
            2.2,
            { c: C.light ? C.ochre : C.yel },
          );
        }
        wash(smooth(oval(0, -20, 24, 23, 8), true), C.yel, { a: 0.28, dx: 0, dy: 0, r: 3 });
        shape(
          [[-5, -2], [-7, -9], [-14, -18], [-11, -32], [0, -37], [12, -32], [14, -18], [7, -9], [5, -2]],
          2.1,
          C.yel,
          { dx: 1, dy: -1, k: 1 },
        );
        ink([[-4, -9], [-5, -20], [0, -15], [5, -20], [4, -9]], 1.4, { c: PUPIL, j: 0.3 });
        ink([[-6, 1], [6, 0]], 2.4);
        ink([[-4, 5], [4, 4]], 2.2);
      },
      sin(t * 5) * 0.08,
      s,
    );
  }

  // 3 — two people who can no longer feel the floor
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
  function lovers(t: number) {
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

  // 5 — small boat (the ducklings and the cat are in lib/ink/critters.ts)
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

  // 7 — two friends, one of them doing all the work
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
  function fish(t: number) {
    // every few seconds, somewhere else, for no reason
    const T = 5,
      q = t - OPENING + 0.45,
      u = wrap(q, T) / 0.95,
      i = wrap(floor(q / T), L.fish.length),
      x = L.fish[i],
      dir = i % 2 ? -1 : 1,
      y = WY + lanes.fish;
    pen.seed = 38000;
    if (u > 1.7) return;
    const drops = (X: number, w: number) => {
      if (w <= 0 || w >= 1) return;
      for (let j = 0; j < 6; j++) {
        const a = PI + 0.35 + j * 0.49,
          r = 6 + w * 22;
        ink(
          [[X + cos(a) * r * 0.8, y + sin(a) * r], [X + cos(a) * (r + 7) * 0.8, y + sin(a) * (r + 7)]],
          2,
          { c: C.rain, a: 1 - w },
        );
      }
      ink(oval(X, y + 3, 9 + w * 24, 2.5 + w * 4, 10), 1.6, { closed: true, c: C.rain, a: 1 - w });
    };
    if (u < 1) {
      const v = u * 2 - 1;
      at(
        x + dir * (u - 0.5) * 78,
        y - 66 * (1 - v * v),
        () => {
          shape(
            [[21, 0], [11, -9], [-5, -9], [-15, -2], [-28, -10], [-24, 0], [-28, 9], [-15, 3], [-4, 9], [11, 8]],
            2,
            C.coral,
            { dx: 1, dy: 1, k: 0.96 },
          );
          shape(oval(11, -3, 3.8, 4, 7), 1.1, null, { fill: EYE, c: PUPIL, j: 0.2 });
          dot(12, -3, 1.7, PUPIL);
          ink([[3, -6], [0, 0], [3, 6]], 1.4, { c: PUPIL });
          ink([[-3, -9], [-7, -16], [3, -10]], 1.6);
        },
        atan2(66 * 4 * v, 78) * dir,
        dir,
        1,
      );
    }
    drops(x - dir * 39, u / 0.6);
    drops(x + dir * 39, (u - 1) / 0.7);
  }
  // sky
  function swift(t: number, k: number) {
    const a = t * (0.62 + k * 0.13) + k * 2.4,
      w = L.bridge ? 150 : 74,
      x = L.dom + cos(a) * w + (L.bridge ? 24 + k * 36 : 0) + sin(a * 2.3) * 18,
      y = L.gy - 262 * L.domk + sin(a * 2) * 34 + k * 28;
    const dir = -sin(a) > 0 ? 1 : -1,
      f = sin(t * 11 + k) * (0.35 + 0.65 * max(0, sin(t * 0.9 + k * 2)));
    at(
      x,
      y,
      () => {
        ink([[-15, 6 + f * 7], [-7, -3 - f * 2], [1, 0], [8, -5 - f * 2], [17, 1 + f * 7]], 2.9, { j: 0.3 });
        ink([[-6, 3], [0, 0], [6, 0]], 3.2, { j: 0.2 });
        ink([[-10, 5], [-5, 2]], 1.2);
        ink([[-10, 2], [-5, 1]], 1.2);
      },
      cos(a * 2) * 0.35 * dir,
      dir * 0.95,
      0.95,
    );
  }
  function cloud(t: number, [x0, y0, k]: [number, number, number], sp: number) {
    const span = xr - xl + 260,
      x = xl - 130 + wrap(x0 - xl + 130 + (t - OPENING) * sp, span),
      y = y0 + yt * 0.35;
    at(
      x,
      y,
      () => {
        ink(
          [
            [-62, 12], [-70, 2], [-56, -8], [-46, -6], [-42, -22], [-20, -28], [-8, -16], [6, -26], [26, -20],
            [28, -6], [48, -10], [58, 4], [48, 13],
          ],
          2,
        );
        ink([[-48, 17], [-10, 19], [32, 16]], 1.7);
        ink([[-28, -10], [-20, -15], [-12, -8]], 1.2);
        wash(smooth([[-40, 10], [-20, 0], [18, -2], [36, 9]], true), C.teal, { a: 0.4, dy: 3 });
      },
      0,
      k,
    );
  }

  // music
  function music(t: number) {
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

  return {
    cyclist,
    bassist,
    stroller,
    idea,
    lovers,
    kayaker,
    soggy,
    grump,
    drizzle,
    rowers,
    swan,
    fish,
    swift,
    cloud,
    glyph,
    music,
  };
}
