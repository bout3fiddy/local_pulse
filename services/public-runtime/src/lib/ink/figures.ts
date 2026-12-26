/** The hand shared by everybody who moves, and the figures that turn up beyond the hero. */
import { TAU, ease, lerp, rnd } from './math';
import { EYE, FEATHER, PUPIL, SKIN } from './palette';
import { oval, smooth, type Pen, type Point, type Stroke } from './pen';

const { sin, cos, abs, floor, min, max, PI, hypot, sqrt } = Math;

type Nose = 'spike' | 'bulb' | 'hook' | 'ski';

const NOSE: Record<Nose, Stroke> = {
  // drawn from the brow, out, and back to the lip
  spike: [[10, -28], [22, -23], [39, -16], [35, -12], [21, -13], [11, -14]],
  bulb: [[10, -28], [17, -27], [27, -26], [31, -17], [24, -11], [11, -13]],
  hook: [[10, -29], [21, -30], [30, -20], [29, -10], [21, -13], [11, -14]],
  ski: [[10, -26], [20, -25], [33, -32], [36, -25], [25, -14], [11, -13]],
};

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

export interface SoggyPose {
  open?: boolean;
  shut?: boolean;
  tilt?: number;
  ey?: number;
  brow?: number;
  /** Length of a step. */
  stride?: number;
  /** Leans the whole body forward, negative for back. */
  lean?: number;
  /** Where the hands are, measured from the hip. The front one holds the umbrella. */
  front?: Point;
  back?: Point;
  /** Angle of the umbrella, or false once it is gone. */
  umbrella?: number | false;
  /** On, off (there is a jumper underneath), or off and swinging from the back hand at this angle. */
  coat?: boolean | number;
}

interface RainColumn {
  /** The cloud. */
  cx: number;
  cy: number;
  /** Street level under the victim, and which way they face. */
  y: number;
  f?: number;
  /** 0..1, for rain that starts and stops. */
  wet?: number;
  /** Height at which the victim gets hit: the umbrella, or lower without one. */
  roof?: number;
  ground: (x: number) => number;
}

/** Each figure is inked live, around its own origin at the feet. */
export function createFigures(pen: Pen) {
  const { g, ink, wash, shape, trace, blot, dot, at, palette: C } = pen;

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

  // The cyclist, and the best-dressed dog in town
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

  /** The umbrella: too small, already broken. Origin at the handle. */
  function brolly() {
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
  }

  /** The yellow raincoat with nobody in it. Origin where it hangs: over a railing or from a hand. */
  function slicker() {
    shape([[-9, 0], [-17, 6], [-23, 26], [-16, 29], [-9, 12]], 1.9, C.yel, { dx: 1, dy: 1, k: 1 }); // sleeve
    shape(
      [[-13, -3], [0, -6], [13, -3], [16, 14], [19, 36], [6, 33], [-4, 38], [-17, 34], [-15, 14]],
      2.2,
      C.yel,
      { dx: 1.6, dy: 1.2, k: 1 },
    );
    shape([[-8, -3], [0, -6], [10, -3], [9, 9], [1, 15], [-7, 9]], 1.8, C.yel, { dx: 0.6, dy: 0.6, k: 1 }); // hood
    ink([[2, 15], [4, 32]], 1.3, { c: PUPIL });
    [20, 27].forEach((y) => dot(-2, y, 1.6, PUPIL));
    shape([[11, -1], [18, 5], [25, 22], [18, 26], [11, 12]], 1.9, C.yel, { dx: 1, dy: 1, k: 1 });
  }

  // Somebody it always rains on
  function soggy(t: number, ph: number, o: SoggyPose) {
    const b = -abs(sin(ph)) * 2.4,
      [fx, fy] = o.front ?? [17, -28],
      [bx, by] = o.back ?? [-17, -8],
      coat = o.coat ?? true;
    legs(-34, ph, o.stride ?? 11, 6, { w: 4.6, shoe: 1.12, c: C.teal });
    at(
      0,
      -32 + b,
      () => {
        if (o.umbrella !== false) at(fx, fy - 2, brolly, (o.umbrella ?? -0.2) + sin(t * 5) * 0.03);
        if (typeof coat === 'number') at(bx, by, slicker, coat);
        hose(-5, -28, bx, by - 1, -5, 3.8);
        dot(bx, by, 3.3);
        if (coat === true) {
          shape(
            [[-21, 9], [-18, -10], [-15, -30], [-5, -40], [8, -38], [14, -22], [21, 8], [2, 12]],
            2.2,
            C.yel,
            { dx: 2, dy: 1.4, k: 0.98 },
          );
          ink([[4, -34], [7, 9]], 1.3, { c: PUPIL });
          [-22, -11, 0].forEach((y) => dot(0, y, 1.7, PUPIL));
          ink([[-13, -6], [-5, -5]], 1.4, { c: PUPIL });
        } else jumper();
        at(
          7,
          -35,
          () => {
            if (coat !== true) locks(-3, -25, 13, 2.5, 5.1, 21, 311, t, 2.1);
            head(0.98, {
              nose: 'hook',
              skin: 3,
              ex: 1.5,
              ey: o.ey ?? 2,
              shut: o.shut || t % 3.9 < 0.12,
              brow: o.brow ?? -3,
              open: o.open,
            });
            if (coat === true)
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
        hose(6, -28, fx - 1, fy, 6, 3.8);
        dot(fx, fy, 3.6);
      },
      o.lean ?? 0.05,
    );
  }
  function jumper() {
    // what the raincoat was hiding all along: somebody's favourite knitwear
    shape(
      [[-13, 4], [-15, -14], [-12, -32], [-4, -38], [7, -37], [12, -24], [14, -8], [12, 4], [0, 7]],
      2.2,
      C.coral,
      { dx: 1.6, dy: 1.2, k: 0.98 },
    );
    ink([[-13, -20], [-8, -15], [-3, -21], [2, -15], [7, -21], [12, -17]], 2.6, { c: FEATHER, j: 0.3 });
    ink([[-14, -11], [0, -8], [13, -11]], 1.8, { c: FEATHER, j: 0.3 });
    ink([[-12, 1], [0, 4], [12, 1]], 1.3, { c: PUPIL, a: 0.8 });
    ink([[-5, -38], [2, -35], [9, -38]], 3.6, { j: 0.3 });
  }

  function grump(t: number, mood: number) {
    // the cloud that does it. mood 1: raining and pleased about it; 0: where did they go?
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

  /** Rain from the cloud at (cx, cy): a private column, not one centimetre wider than its victim. */
  function drizzle(t: number, { cx, cy, y, f = 1, wet = 1, roof = 151, ground }: RainColumn) {
    for (let i = 0; i < 48 && wet > 0.02; i++) {
      const v = t * 1.9 + rnd(i + 300),
        e = floor(v),
        u = v - e,
        r = lerp(-43, 45, (i + rnd(i * 17 + e * 5 + 3)) / 48),
        hit = r * f > -11 && r * f < 37 ? -roof : 0,
        y1 = hit ? y + hit : ground(cx + r),
        y0 = cy + 15,
        Y = y0 + u * (y - y0),
        X = cx + r - (u - 0.4) * 9;
      pen.seed = 37000 + i * 6;
      pen.alpha = wet;
      if (Y < y1 - 5)
        ink([[X + 1, Y], [X - 1.4, Y + 10]], 2.5, { c: C.rain, j: 0.2, blunt: true });
      else if (Y < y1 + 20) {
        const w = (Y - y1 + 5) / 25;
        [-1, 1].forEach((s) =>
          ink(
            [[X + s * (3 + w * 6), y1 - 3 - w * 7], [X + s * (6 + w * 8), y1 - 5 - w * 8]],
            1.7,
            { c: C.rain, a: 1 - w, j: 0.2 },
          ),
        );
      }
      pen.alpha = 1;
    }
  }

  /** A little sign: 0 and 1 are notes, 2 a star, 4 a heart, anything else a squiggle. */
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
    } else if (kind === 4) {
      shape([[0, 9], [-10, -1], [-8, -9], [-1, -5], [6, -10], [11, -2]], 1.6, c, { dx: 0.8, dy: 0.8, k: 1 });
    } else
      ink([[-15, 3], [-9, -6], [-4, 5], [2, -7], [7, 5], [14, -4]], 2.6, { c });
  }

  return { hose, shoe, head, locks, legs, pennant, cyclist, soggy, brolly, slicker, grump, drizzle, glyph };
}
