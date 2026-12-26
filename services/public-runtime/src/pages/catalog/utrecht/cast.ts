/** Everybody who moves. Each figure is inked live, around its own origin at the feet. */
import { TAU, clamp, ease, lerp, pop, rnd, wrap } from '@/lib/ink/math';
import { EYE, FEATHER, PUPIL, SKIN } from '@/lib/ink/palette';
import { oval, smooth, type Pen, type Point, type Stroke } from '@/lib/ink/pen';
import type { Stage } from './stage';

const { sin, cos, abs, min, max, floor, PI, hypot, atan2, sqrt } = Math;

/** Second of the loop that the first frame shows, so everybody is mid-gag on arrival. */
export const OPENING = 9;

type Nose = 'spike' | 'bulb' | 'hook' | 'ski';

const NOSE: Record<Nose, Stroke> = {
  // drawn from the brow, out, and back to the lip
  spike: [[10, -28], [22, -23], [39, -16], [35, -12], [21, -13], [11, -14]],
  bulb: [[10, -28], [17, -27], [27, -26], [31, -17], [24, -11], [11, -13]],
  hook: [[10, -29], [21, -30], [30, -20], [29, -10], [21, -13], [11, -14]],
  ski: [[10, -26], [20, -25], [33, -32], [36, -25], [25, -14], [11, -13]],
};

const TUNE = [0, 3, 2, 1, 0, 2, 3, 1];

interface HeadOptions {
  nose: Nose;
  skin?: number;
  tilt?: number;
  shut?: boolean;
  open?: boolean;
  /** Raised eyebrows, negative for worried. */
  brow?: number;
  /** Where the pupils point. */
  ex?: number;
  ey?: number;
}

interface LegOptions {
  x?: number;
  w?: number;
  shoe?: number;
  c?: string;
}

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

export interface SoggyPose {
  run?: boolean;
  open?: boolean;
  shut?: boolean;
  hop?: number;
  dry?: number;
  sag?: number;
  tilt?: number;
  ey?: number;
  brow?: number;
}

export function createCast(pen: Pen, stage: Stage) {
  const { g, ink, wash, shape, trace, blot, dot, at, palette: C } = pen;
  const { plan: L, WY, xl, xr, yt, lanes } = stage;

  const hose = (x1: number, y1: number, x2: number, y2: number, b: number, w = 3.4, c?: string) => {
    const dx = x2 - x1,
      dy = y2 - y1,
      m = hypot(dx, dy) || 1;
    ink(
      [[x1, y1], [(x1 + x2) / 2 - (dy / m) * b, (y1 + y2) / 2 + (dx / m) * b], [x2, y2]],
      w,
      { blunt: true, j: 0.5, c },
    );
  };
  function knee(hx: number, hy: number, fx: number, fy: number, a: number, b: number, dir = 1): Point {
    const dx = fx - hx,
      dy = fy - hy,
      m = min(hypot(dx, dy), a + b - 0.5),
      p = (a * a - b * b + m * m) / (2 * m),
      q = sqrt(max(0, a * a - p * p)) * dir,
      r = hypot(dx, dy) || 1;
    return [hx + (dx * p) / r + (dy * q) / r, hy + (dy * p) / r - (dx * q) / r];
  }
  const shoe = (x: number, y: number, r = 0, k = 1, c?: string | null) =>
    at(
      x,
      y,
      () => {
        blot([[-5, -6], [1, -7], [8, -4], [15, -2.5], [15, 1.4], [-5, 1.4]], C.ink);
        if (c)
          blot([[2, -5], [8, -3], [13, -1.5], [5, -1]], c);
      },
      r,
      k,
    );

  // Profile head. Origin at the neck, facing right.
  function head(k: number, o: HeadOptions) {
    const skin = SKIN[o.skin || 0];
    at(
      0,
      0,
      () => {
        shape(
          [[-7, 5], [-14, -6], [-17, -21], [-12, -36], [0, -42], [10, -38], [13, -28], [13, -13], [13, -4], [6, 4]],
          2,
          skin,
          { a: 1, j: 0.6, dx: 1.6, dy: 1.2, k: 1 },
        );
        const n = smooth(NOSE[o.nose]);
        g.fillStyle = C.paper;
        trace(n);
        g.fill();
        wash(n, skin, { a: 1, dx: 0.8, dy: 0.6, k: 1, r: 0.6 });
        blot([[6, -27], [15, -26.5], [16, -20], [15, -14.5], [6, -14]], skin);
        ink(n, 2, { raw: true, j: 0.5 }); // no seam where nose meets face
        blot(oval(1, -11, 5, 3.6, 8), C.coral, 0.62);
        shape(oval(-8, -18, 4, 5.4, 8), 1.5, skin, { a: 1, dx: 0.6, dy: 0.5, j: 0.3 });
        if (o.shut) {
          ink([[0, -26], [4, -29.5], [9, -26]], 2, { j: 0.2, c: PUPIL });
        } else {
          [[12, -29, 3.6, 5.8], [4, -28, 5, 6.8]].forEach(([x, y, a, b]) => {
            shape(oval(x, y, a, b, 8), 1.2, null, { fill: EYE, j: 0.25, c: PUPIL });
            dot(x + (o.ex ?? 1.5), y + (o.ey ?? 0), 2.1, PUPIL);
          });
        }
        const m = NOSE[o.nose][2];
        blot(oval(m[0] - 3, m[1] + (o.nose === 'hook' ? 1 : 4), 4, 3.2, 7), C.coral, 0.7);
        const b = o.brow ?? 0;
        ink([[-2, -38 - b], [4, -41 - b], [10, -38 - b]], 2.5, { j: 0.3 });
        if (o.open)
          shape(
            [[13, -9], [5, -9], [2, -4], [7, 1], [13, -2]],
            1.4,
            C.coral,
            { dx: 0, dy: 0, k: 1, j: 0.3, fill: PUPIL, c: PUPIL },
          );
        else
          ink([[14, -7], [8, -4], [1, -8]], 1.8, { j: 0.3, c: PUPIL });
      },
      o.tilt || 0,
      k,
    );
  }
  const locks = (
    x: number,
    y: number,
    n: number,
    a0: number,
    a1: number,
    len: number,
    k: number,
    t: number,
    w = 1.7,
    c?: string,
  ) => {
    for (let i = 0; i < n; i++) {
      const a = lerp(a0, a1, i / max(1, n - 1)) + (rnd(k + i) - 0.5) * 0.4,
        l = len * (0.7 + 0.6 * rnd(k * 3 + i)),
        s = sin(t * 7 + i * 1.7) * 0.16,
        r = 5;
      ink(
        [
          [x + cos(a) * r, y + sin(a) * r], [x + cos(a + 0.25) * l * 0.6, y + sin(a + 0.25) * l * 0.6],
          [x + cos(a - 0.1 + s) * l, y + sin(a - 0.1 + s) * l],
        ],
        w,
        { c, j: 0.7 },
      );
    }
  };
  function legs(hy: number, ph: number, stride: number, lift: number, o: LegOptions = {}) {
    for (let i = 1; i >= 0; i--) {
      const a = ph + i * PI,
        up = max(0, sin(a)),
        fx = -cos(a) * stride + (o.x || 0),
        fy = -up * lift;
      const hx = (o.x || 0) + (i ? 3 : -3);
      hose(hx, hy, fx, fy - 3, -(4 + up * 9), o.w || 4.2);
      shoe(fx, fy, up * (cos(a) > 0 ? 0.5 : -0.35), o.shoe || 1, i ? null : o.c);
    }
  }
  function pennant(
    x: number,
    y: number,
    len: number,
    amp: number,
    wd: number,
    t: number,
    sp: number,
    c: string,
    tail = 1,
  ) {
    // long scarf streaming to the left
    const n = 9,
      up: Stroke = [],
      dn: Stroke = [];
    for (let i = 0; i <= n; i++) {
      const u = i / n,
        X = x - len * u,
        Y = y + sin(u * 6.6 - t * sp) * amp * u ** 0.75 - len * 0.1 * u * tail,
        h = wd * (0.55 + u * 0.55) * 0.5;
      up.push([X, Y - h]);
      dn.push([X + sin(t * sp + i) * 1, Y + h]);
    }
    const e = up[n],
      f = dn[n];
    shape(up.concat(dn.slice().reverse()), 1.9, c, { dx: -2, dy: 2.2, k: 1 });
    for (let i = 0; i < 4; i++) {
      const Y = lerp(e[1], f[1], i / 3);
      ink([[e[0], Y], [e[0] - 7, Y + sin(t * sp * 1.3 + i) * 3 - 1]], 1.4, { j: 0.3 });
    }
    for (const i of [7, 8]) ink([up[i], dn[i]], 1.5, { c: PUPIL, j: 0.3, a: 0.75 });
  }

  // 1 — the cyclist, and the best-dressed dog in town
  function cyclist(t: number, dist: number, slope: number, wind: boolean) {
    const spin = dist / 27,
      ped = dist / 46,
      whee = ease((slope - 0.05) / 0.12),
      bob = sin(ped * 2) * 1.5;
    const wheel = (x: number) => {
      ink(oval(x, -28, 27, 27, 14), 2.7, { closed: true, j: 0.8 });
      ink(oval(x, -28, 23, 23, 12), 1, { closed: true, a: 0.7 });
      for (let i = 0; i < 6; i++) {
        const a = spin + (i * PI) / 3;
        ink([[x, -28], [x + cos(a) * 23, -28 + sin(a) * 23]], 0.8, { a: 0.65, j: 0.3 });
      }
      dot(x, -28, 3);
    };
    const foot = (i: number): Point => {
      const a = ped + i * PI;
      return [
        lerp(-4 + cos(a) * 11, 34 - i * 20, whee),
        lerp(-28 + sin(a) * 11, -34 + i * 16 + sin(t * 9 + i) * 2, whee),
      ];
    };
    const leg = (i: number) => {
      const f = foot(i),
        h: Point = [-20, -74 + bob],
        k = knee(h[0], h[1], f[0], f[1] - 4, 33, 33, 1);
      ink(
        [
          h,
          [lerp(h[0], k[0], 0.55), lerp(h[1], k[1], 0.55)],
          k,
          [lerp(k[0], f[0], 0.5) - 1, lerp(k[1], f[1], 0.5)],
          [f[0], f[1] - 4],
        ],
        4.6,
        { blunt: true, j: 0.5 },
      );
      shoe(f[0], f[1], -whee * 0.7, 1.1, i ? null : C.coral);
    };
    leg(1);
    wheel(-42);
    wheel(44);
    ink([[-68, -40], [-56, -58], [-38, -61], [-20, -52]], 1.9);
    ink([[24, -53], [40, -61], [58, -55], [70, -42]], 1.9); // mudguards
    ink([[33, -76], [26, -48], [10, -30], [-4, -28]], 3.6, { c: C.coral, a: 0.95 });
    ink([[33, -76], [26, -48], [10, -30], [-4, -28]], 1.5, { j: 1.6 });
    ink([[34, -66], [20, -52], [-14, -56]], 1.6);
    ink([[-4, -28], [-19, -70]], 2.6);
    ink([[-42, -28], [-15, -58]], 1.8);
    shape([[-46, -33], [-4, -36], [5, -28], [-4, -20], [-46, -23]], 1.6, C.coral, { dx: 1 });
    ink([[31, -88], [35, -62], [44, -28]], 2.8);
    ink([[31, -88], [24, -95], [9, -88]], 2.7);
    dot(9, -88, 2.8);
    ink([[-66, -63], [-26, -63]], 2.2);
    ink([[-60, -63], [-42, -30]], 1.2);
    ink([[-31, -72], [-22, -76], [-9, -73]], 5, { blunt: true });
    leg(0);
    {
      const a = ped;
      ink([[-4 - cos(a) * 11, -28 - sin(a) * 11], [-4 + cos(a) * 11, -28 + sin(a) * 11]], 2);
    }
    const sx = -9,
      sy = -116 + bob;
    pennant(sx - 3, sy + 1, 104, 13, 12, t, 9.5, C.yel);
    shape(
      [[-29, -73 + bob], [-28, -94 + bob], [sx - 11, sy + 4], [sx + 5, sy], [-3, -96 + bob], [-8, -73 + bob]],
      2.1,
      C.teal,
    );
    hose(sx - 1, sy + 10, 10, -90, 8, 4);
    at(sx + 1, sy, () => {
      locks(-10, -20, 8, 2.5, 3.9, 25, 11, t, 2);
      head(1.12, {
        nose: 'spike',
        open: whee > 0.4 || wind,
        tilt: -0.1 - whee * 0.16 + sin(ped * 2) * 0.03,
        brow: whee * 4,
        shut: t % 3.7 < 0.12,
      });
      at(
        0,
        0,
        () => {
          shape([[-18, -31], [-15, -48], [-2, -55], [9, -48], [12, -37]], 2, C.coral);
          ink([[-19, -31], [-3, -37], [13, -36]], 4, { j: 0.5 });
          shape(oval(-8, -60, 6.5, 6.5, 7), 1.7, C.yel, { j: 1.2 });
        },
        -0.1 - whee * 0.16,
        1.05,
      );
    });
    ink([[sx - 9, sy + 1], [sx, sy + 5], [sx + 9, sy]], 8.5, { blunt: true, c: C.ink });
    ink([[sx - 8, sy + 1], [sx, sy + 4.6], [sx + 8, sy]], 5.4, { blunt: true, c: C.yel });
    // dog
    at(52, -88, () => {
      const f = sin(t * 13),
        y = sin(t * 6) * 1.4,
        ear = (p: Stroke) => {
          ink(p, 9.5, { blunt: true, j: 0.4 });
          ink(p, 5.6, { blunt: true, j: 0.4, c: C.ochre });
        };
      ear([[-8, -15 + y], [-22, -21 + y + f * 5], [-34, -17 + y + f * 10]]);
      shape(
        [
          [-10, 8], [-12, -10 + y], [-6, -22 + y], [6, -23 + y], [11, -16 + y], [23, -13 + y], [23, -6 + y],
          [10, -4 + y], [9, 8],
        ],
        2,
        C.ochre,
        { k: 0.6, dx: -5, dy: -2 },
      );
      blot(oval(23, -13 + y, 4, 3.2, 7), C.ink);
      dot(5, -15 + y, 2.1);
      ink([[1, -21 + y], [6, -22 + y]], 1.4);
      shape([[13, -5 + y], [19, -5 + y], [17, 4 + y + f], [12, 3 + y + f]], 1.2, C.coral, { dx: 0, dy: 0, j: 0.3 });
      ear([[-3, -15 + y], [-19, -16 + y - f * 4], [-30, -8 + y - f * 11]]);
    });
    shape([[34, -89], [72, -90], [66, -62], [40, -62]], 2.1, C.ochre, { poly: true });
    for (let i = 1; i < 4; i++)
      ink([[35 + i * 1.5, -89 + i * 7], [71 - i * 1.5, -90 + i * 7]], 1, { a: 0.85 });
    for (let i = 1; i < 5; i++)
      ink([[34 + i * 7.6, -89], [40 + i * 5.2, -62]], 1, { a: 0.85 });
    for (let i = 0; i < 3; i++) {
      const u = (t * 1.6 + i * 0.37) % 1;
      ink([[-88 - u * 46, -30 - i * 25], [-112 - u * 60, -29 - i * 25]], 1.6, { a: (1 - u) * 0.75 });
    }
  }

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
  // 6 — somebody it always rains on
  function soggy(t: number, ph: number, o: SoggyPose) {
    const b = -abs(sin(ph)) * 2.4,
      hop = o.hop || 0,
      dry = o.dry || 0;
    legs(-34, ph, o.run ? 23 : 11, o.run ? 18 : 6, { w: 4.6, shoe: 1.12, c: C.teal });
    at(
      0,
      -32 + b + hop,
      () => {
        const ux = lerp(17, 25, dry); // the umbrella: too small, already broken
        at(
          ux,
          -30,
          () => {
            ink([[0, 9], [2, -20], [-3, -44], [-1, -74]], 2.2, { blunt: true });
            ink([[0, 9], [1, 15], [7, 15], [8, 10]], 2.2);
            at(-1, -70, () => {
              const p: Stroke = [
                [-29, 5], [-24, -11], [-7, -21], [11, -18], [24, -6], [27, 13], [19, 5], [9, 7], [0, 2], [-10, 7],
                [-19, 2],
              ];
              shape(p, 2.1, C.coral, { dx: 1.4, dy: 1.2 });
              ink([[0, -20], [-10, 6]], 1.1);
              ink([[2, -20], [10, 6]], 1.1);
              ink([[0, -20], [1, -28]], 2);
              ink([[27, 13], [33, 21]], 1.6);
              ink([[-29, 5], [-36, 0]], 1.6);
              blot([[-19, -6], [-14, -11], [-11, -5], [-16, -2]], C.paper);
            });
          },
          lerp(-0.2, 0.42, dry) + sin(t * 5) * 0.03 - (o.run ? 0.7 : 0),
        );
        hose(-5, -28, -17, -9 - dry * 24, -5, 3.8);
        dot(-17, -8 - dry * 24, 3.3);
        shape(
          [[-21, 9], [-18, -10], [-15, -30], [-5, -40], [8, -38], [14, -22], [21, 8], [2, 12]],
          2.2,
          C.yel,
          { dx: 2, dy: 1.4, k: 0.98 },
        );
        ink([[4, -34], [7, 9]], 1.3, { c: PUPIL });
        [-22, -11, 0].forEach((y) => dot(0, y, 1.7, PUPIL));
        ink([[-13, -6], [-5, -5]], 1.4, { c: PUPIL });
        at(
          7,
          -35 + (o.sag || 0),
          () => {
            head(0.98, {
              nose: 'hook',
              skin: 3,
              ex: 1.5,
              ey: o.ey ?? 2,
              shut: o.shut || t % 3.9 < 0.12,
              brow: o.brow ?? -3,
              open: o.open,
            });
            shape(
              [
                [-9, 5], [-21, -4], [-24, -22], [-17, -42], [-22, -53], [-2, -48], [12, -41], [19, -30], [8, -34],
                [-3, -32], [-8, -20], [-6, -6],
              ],
              2.1,
              C.yel,
              { dx: 0.8, dy: 0.6, k: 1 },
            ); // hood
          },
          o.tilt ?? 0.2,
        );
        hose(6, -28, ux - 1, -28, 6, 3.8);
        dot(ux, -28, 3.6);
      },
      o.run ? 0.24 : 0.05,
    );
  }
  function grump(t: number, mood: number) {
    // mood 1: raining and pleased about it; 0: where did they go?
    shape(
      [
        [-40, 11], [-49, -2], [-37, -16], [-25, -15], [-17, -31], [4, -35], [19, -23], [35, -22], [48, -6], [41, 11],
        [16, 15], [-14, 13],
      ],
      2.4,
      C.storm,
      { a: 1, dx: 1.5, dy: 1, k: 1, dbl: true },
    );
    ink([[-32, 5], [-20, 8], [-8, 5]], 1.5, { c: PUPIL, a: 0.6 });
    ink([[14, 8], [26, 7], [34, 3]], 1.5, { c: PUPIL, a: 0.6 });
    [[-9, 1], [11, -1]].forEach(([x, s]) => {
      shape(oval(x, -9, 5.4, lerp(6.6, 4.6, mood), 8), 1.1, null, { fill: EYE, c: PUPIL, j: 0.25 });
      dot(x + (1 - mood) * sin(t * 7) * 2.6, -9 + mood * 2, 2.1, PUPIL);
      ink(
        [
          [x - 8, -17 + (s > 0 ? -3 : 5) * mood - (1 - mood) * 3],
          [x + 8, -17 + (s > 0 ? 5 : -3) * mood - (1 - mood) * 3],
        ],
        3.2,
        { c: PUPIL, j: 0.3 },
      );
    });
    if (mood > 0.5)
      ink([[-6, 6], [1, 1.5], [8, 6]], 2.3, { c: PUPIL, j: 0.3 });
    else blot(oval(1, 4, 3.2, 3.8, 7), PUPIL);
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
  function glyph(kind: number, c: string) {
    if (kind === 0) {
      blot(oval(-3, 0, 6, 4.4, 8, -0.4), c);
      ink([[2, -1], [3, -24]], 2.1, { c, blunt: true });
      ink([[3, -24], [11, -20], [10, -12]], 2.7, { c });
    } else if (kind === 1) {
      blot(oval(-10, 1, 5.6, 4.2, 8, -0.4), c);
      blot(oval(8, -2, 5.6, 4.2, 8, -0.4), c);
      ink([[-5, 0], [-4, -21]], 2, { c, blunt: true });
      ink([[13, -3], [14, -25]], 2, { c, blunt: true });
      ink([[-5, -21], [15, -25]], 4.4, { c, blunt: true });
    } else if (kind === 2) {
      const p: Stroke = [];
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * TAU - PI / 2,
          r = i % 2 ? 4.4 : 11;
        p.push([cos(a) * r, sin(a) * r]);
      }
      shape(p, 1.6, c, { poly: true, dx: 1, dy: 1 });
    } else
      ink([[-15, 3], [-9, -6], [-4, 5], [2, -7], [7, 5], [14, -4]], 2.6, { c });
  }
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
    rowers,
    swan,
    fish,
    swift,
    cloud,
    glyph,
    music,
  };
}
