/** The bass player (mostly bass) wobbles down the steps and does not fit through the door. */
import { createFigures } from '@/lib/ink/figures';
import { ease, wrap } from '@/lib/ink/math';
import type { Point, Stroke } from '@/lib/ink/pen';
import { OPENING, beats } from '../timeline';
import { throughDoor } from './cellarDoor';
import type { Act } from './types';

const { sin, cos, abs, PI, exp } = Math;

interface BassistPose {
  bonk?: number;
}

/** Seconds between two visits. */
const LOOP = 21;

export const bassPlayer: Act = (pen, stage) => {
  const { ink, shape, dot, at, palette: C } = pen;
  const { plan: L, anchors, xl } = stage;
  const { wharfY: WY } = anchors;
  const { hose, head, locks, legs } = createFigures(pen);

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

  const { stepsTop, stepsFoot } = anchors;
  const threshold: Point = [L.door - 6, WY];
  const script = beats([
    { name: 'walk', from: [xl - 70, anchors.streetY], to: stepsTop, speed: 74 },
    { name: 'stairs', to: stepsFoot, speed: 50 },
    { name: 'walk', to: threshold, speed: 58 },
    { name: 'bonk', seconds: 1.5 },
    { name: 'in', to: [L.door + 105, WY], seconds: 1.5 },
  ]);
  // whatever the screen, the first frame finds the bass on the stairs
  const offset = script.when('stairs', L.bass) - OPENING;

  function draw(t: number) {
    const p = script.at(wrap(t + offset, LOOP));
    if (!p) return;
    pen.seed = 10000;
    const ph = (p.dist * PI) / 30;
    if (p.beat === 'bonk') {
      // the neck does not fit. the neck never fits.
      const hit = exp(-p.s * 4) * cos(p.s * 26),
        dip = ease((p.s - 0.8) / 0.5);
      at(
        p.x - 5 + hit * 6 - (1 - dip) * 6,
        WY,
        () => bassist(t, 0, { bonk: 0.18 * abs(hit) - dip * 0.7 }),
        dip * 0.1,
        1 + dip * 0.03,
        1 - dip * 0.17,
      );
      if (p.s < 0.75)
        at(p.x - 26, WY - 146, () => {
          for (let i = 0; i < 6; i++) {
            const a = i * 1.05 + 0.4,
              r = 9 + p.s * 26;
            ink(
              [[cos(a) * r, sin(a) * r], [cos(a) * (r + 9), sin(a) * (r + 9)]],
              2.4,
              { c: i % 2 ? C.coral : C.ink, a: 1 - p.s },
            );
          }
        });
    } else if (p.beat === 'in') throughDoor(pen, stage, () => at(p.x, WY, () => bassist(t, ph, { bonk: -0.7 }), 0.1, 1.03, 0.83));
    else {
      const hop = p.beat === 'stairs' ? -abs(sin(ph)) * 7 : 0;
      at(p.x, p.y + hop, () => bassist(t, ph, {}), p.beat === 'stairs' ? sin(ph) * 0.05 + 0.05 : 0);
    }
  }

  return { draw };
};
