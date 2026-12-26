/** The curious passerby reads the pillar, gets an idea and skips off to the cellar. */
import { createFigures } from '@/lib/ink/figures';
import { ease, lerp, pop, wrap } from '@/lib/ink/math';
import { PUPIL } from '@/lib/ink/palette';
import { oval, smooth } from '@/lib/ink/pen';
import { OPENING, beats } from '../timeline';
import { throughDoor } from './cellarDoor';
import type { Act } from './types';

const { sin, cos, abs, max, PI, exp } = Math;

interface StrollerPose {
  idle?: boolean;
  skip?: boolean;
  lit?: boolean;
  lean?: number;
  hop?: number;
  think?: number;
  tilt?: number;
  ey?: number;
}

/** Seconds between two visits. */
const LOOP = 21;

export const posterPasserby: Act = (pen, stage) => {
  const { ink, wash, shape, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl } = stage;
  const { wharfY: WY } = anchors;
  const { hose, shoe, head, locks, legs, pennant } = createFigures(pen);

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

  const { streetY, posterGaze, stepsTop, stepsFoot } = anchors;
  const script = beats([
    { name: 'walk', from: [xl - 70, streetY], to: posterGaze, speed: 66 },
    { name: 'look', seconds: 3.8 },
    { name: 'skip', to: stepsTop, speed: 98 },
    { name: 'stairs', to: stepsFoot, speed: 74 },
    { name: 'skip', to: [L.door - 6, WY], speed: 84 },
    { name: 'in', to: [L.door + 105, WY], seconds: 1.1 },
  ]);
  // whatever the screen, the first frame finds the idea just arriving
  const offset = script.when('look') + 2.9 - OPENING;

  function draw(t: number) {
    const p = script.at(wrap(t + offset, LOOP));
    if (!p) return;
    pen.seed = 14000;
    const ph = (p.dist * PI) / 38;
    if (p.beat === 'look') {
      const s = p.s,
        lit = s > 1.9,
        hop = lit ? -abs(sin((s - 1.9) * 5.2)) * 17 * exp(-(s - 1.9) * 0.9) : 0,
        lean = ease(s / 0.6) * (lit ? 1 - ease((s - 1.9) / 0.15) : 1);
      at(p.x, streetY, () =>
        stroller(t, 0, {
          idle: true,
          lean,
          hop,
          lit,
          think: ease((s - 0.4) / 0.5) * (lit ? 1 - ease((s - 1.9) / 0.2) : 1),
          tilt: lit ? -0.12 : lean * (0.1 + sin(s * 6) * 0.1),
          ey: lit ? -2 : sin(s * 5) * 2.4,
        }),
      );
      if (lit) at(p.x + 2, streetY - 158 + hop, () => idea(pop((s - 1.9) * 1.7) * (1 - ease((s - 3.6) / 0.2)), t));
    } else if (p.beat === 'in') throughDoor(pen, stage, () => at(p.x, WY, () => stroller(t, ph, { skip: true }), 0, 0.84));
    else
      at(
        p.x,
        p.y,
        () => stroller(t, ph, { skip: p.beat !== 'walk' }),
        0,
        p.beat === 'skip' && p.y === WY ? lerp(1, 0.84, p.u) : 1,
      );
  }

  return { draw };
};
