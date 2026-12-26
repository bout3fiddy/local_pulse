/** Who goes where, and when: the loops that move the cast through the scene. */
import { TAU, clamp, ease, lerp, pop, rnd, wrap } from '@/lib/ink/math';
import { PUPIL } from '@/lib/ink/palette';
import { oval, type Pen, type Point } from '@/lib/ink/pen';
import { duckling, cat } from '@/lib/ink/critters';
import { OPENING, createCast, type SoggyPose } from './cast';
import type { Stage } from './stage';

const { sin, cos, abs, min, max, floor, PI, hypot, atan2, exp } = Math;

const LOOP = 21;

type Act = 'walk' | 'stairs' | 'bonk' | 'in' | 'look' | 'skip' | 'trudge' | 'up' | 'dash' | 'smug' | 'caught' | 'turn';

/** One leg of a journey from `a` to `b`, either at speed `v` or lasting `d` seconds. */
type Leg = { k: Act; a: Point; b: Point; f?: number } & ({ v: number; d?: never } | { d: number; v?: never });

function track(legs: Leg[]) {
  let total = 0;
  const segs = legs.map((leg) => {
    const len = hypot(leg.b[0] - leg.a[0], leg.b[1] - leg.a[1]);
    const seg = { k: leg.k, a: leg.a, b: leg.b, f: leg.f ?? 1, len, t0: total, d: leg.d ?? len / leg.v };
    total += seg.d;
    return seg;
  });
  return { segs, T: total };
}

/** Position on a track at time t: `u` is progress through the leg, `s` the seconds spent in it. */
function poseAt(tr: ReturnType<typeof track>, t: number) {
  let dist = 0;
  for (const s of tr.segs) {
    if (t < s.t0 + s.d) {
      const u = (t - s.t0) / s.d;
      return {
        k: s.k,
        f: s.f,
        u,
        s: t - s.t0,
        x: lerp(s.a[0], s.b[0], u),
        y: lerp(s.a[1], s.b[1], u),
        dist: dist + s.len * u,
      };
    }
    dist += s.len;
  }
  return null;
}

export function createChoreography(pen: Pen, stage: Stage) {
  const { g, ink, trace, blot, at, palette: C } = pen;
  const { plan: L, WY, xl, xr, yb, lanes, road, doorway } = stage;
  const {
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
  } = createCast(pen, stage);

  const g0: Point = [L.st0, L.gy],
    g1: Point = [L.st1 + 10, WY],
    d: Point = [L.door - 6, WY],
    look: Point = [L.look, L.gy],
    start: Point = [xl - 70, L.gy];
  const bassTrack = track([
    { k: 'walk', a: start, b: g0, v: 74 },
    { k: 'stairs', a: g0, b: g1, v: 50 },
    { k: 'walk', a: g1, b: d, v: 58 },
    { k: 'bonk', a: d, b: d, d: 1.5 },
    { k: 'in', a: d, b: [L.door + 105, WY], d: 1.5 },
  ]);
  const walkTrack = track([
    { k: 'walk', a: start, b: look, v: 66 },
    { k: 'look', a: look, b: look, d: 3.8 },
    { k: 'skip', a: look, b: g0, v: 98 },
    { k: 'stairs', a: g0, b: g1, v: 74 },
    { k: 'skip', a: g1, b: d, v: 84 },
    { k: 'in', a: d, b: [L.door + 105, WY], d: 1.1 },
  ]);
  // whatever the screen, the first frame finds the bass on the stairs and the idea just arriving
  const bassOffset = bassTrack.segs[1].t0 + bassTrack.segs[1].d * L.bass - OPENING;
  const walkOffset = walkTrack.segs[1].t0 + 2.9 - OPENING;
  const [ra, rm, rd, rb, r0] = L.rain,
    f = rm > ra ? 1 : -1,
    P = (x: number): Point => [x, 0];
  const rainTrack = track([
    { k: 'trudge', a: P(ra), b: P(rm), v: 27, f },
    { k: 'up', a: P(rm), b: P(rm), d: 1.8, f },
    { k: 'dash', a: P(rm), b: P(rd), d: 0.8, f },
    { k: 'smug', a: P(rd), b: P(rd), d: 2.8, f },
    { k: 'caught', a: P(rd), b: P(rd), d: 1.5, f },
    { k: 'trudge', a: P(rd), b: P(rb), v: 27, f },
    { k: 'turn', a: P(rb), b: P(rb), d: 0.6, f },
    { k: 'trudge', a: P(rb), b: P(ra), v: 27, f: -f },
    { k: 'turn', a: P(ra), b: P(ra), d: 0.6, f: -f },
  ]);
  const rainOffset = r0 - OPENING;

  const inside = (fn: () => void) => {
    g.save();
    trace(doorway(-1));
    g.clip();
    fn();
    g.restore();
  };
  const bikeX = (t: number) => xl - 180 + wrap(L.bike - xl + 180 + (t - OPENING) * 118, xr - xl + L.bikeGap);

  function drawBass(t: number) {
    const p = poseAt(bassTrack, wrap(t + bassOffset, LOOP));
    if (!p) return;
    pen.seed = 10000;
    const ph = (p.dist * PI) / 30;
    if (p.k === 'bonk') {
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
    } else if (p.k === 'in') inside(() => at(p.x, WY, () => bassist(t, ph, { bonk: -0.7 }), 0.1, 1.03, 0.83));
    else {
      const hop = p.k === 'stairs' ? -abs(sin(ph)) * 7 : 0;
      at(p.x, p.y + hop, () => bassist(t, ph, {}), p.k === 'stairs' ? sin(ph) * 0.05 + 0.05 : 0);
    }
  }
  function drawWalker(t: number) {
    const p = poseAt(walkTrack, wrap(t + walkOffset, LOOP));
    if (!p) return;
    pen.seed = 14000;
    const ph = (p.dist * PI) / 38;
    if (p.k === 'look') {
      const s = p.s,
        lit = s > 1.9,
        hop = lit ? -abs(sin((s - 1.9) * 5.2)) * 17 * exp(-(s - 1.9) * 0.9) : 0,
        lean = ease(s / 0.6) * (lit ? 1 - ease((s - 1.9) / 0.15) : 1);
      at(p.x, L.gy, () =>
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
      if (lit) at(p.x + 2, L.gy - 158 + hop, () => idea(pop((s - 1.9) * 1.7) * (1 - ease((s - 3.6) / 0.2)), t));
    } else if (p.k === 'in') inside(() => at(p.x, WY, () => stroller(t, ph, { skip: true }), 0, 0.84));
    else
      at(
        p.x,
        p.y,
        () => stroller(t, ph, { skip: p.k !== 'walk' }),
        0,
        p.k === 'skip' && p.y === WY ? lerp(1, 0.84, p.u) : 1,
      );
  }
  function drawRain(t: number) {
    // the cloud has exactly one hobby
    const p = poseAt(rainTrack, wrap(t + rainOffset, rainTrack.T));
    if (!p) return;
    const away = L.rain[1],
      gone = p.k === 'dash' || p.k === 'smug',
      chase = p.k === 'smug' ? ease((p.s - 1.3) / 0.8) : 0;
    const cx = p.k === 'dash' ? away : p.k === 'smug' ? lerp(away, p.x, chase) : p.x,
      cy = road(cx) - 216 + sin(t * 2.1) * 2.4,
      wet = p.k === 'dash' ? 1 - ease(p.u * 2) : p.k === 'smug' ? ease((p.s - 2.05) / 0.4) : 1;
    const f = p.k === 'turn' && p.u > 0.5 ? -p.f : p.f,
      y = road(p.x),
      slope = (road(p.x + 12) - road(p.x - 12)) / 24,
      ph = (p.dist * PI) / (p.k === 'dash' ? 42 : 20);
    pen.seed = 36000;
    pen.alpha = wet;
    ink([[p.x - 34, y + 2], [p.x - 8, y + 5], [p.x + 18, y + 3], [p.x + 36, y + 5]], 2.6, { c: C.rain, a: 0.8 });
    pen.alpha = 1;
    const o: SoggyPose =
      p.k === 'up'
        ? { tilt: -0.24, ey: -2.4, brow: 2 }
        : p.k === 'dash'
          ? { run: true, tilt: 0.02, ey: 0, brow: 4, open: true }
          : p.k === 'smug'
            ? p.s < 2.15
              ? { tilt: -0.1, shut: p.s > 0.5, brow: 3, dry: ease(p.s / 0.4) * (1 - ease((p.s - 2) / 0.2)) }
              : { tilt: -0.2, ey: -2.4, brow: 5, open: true }
            : p.k === 'caught'
              ? {
                  tilt: lerp(-0.1, 0.3, ease(p.s / 0.8)),
                  sag: ease(p.s / 0.8) * 5,
                  brow: -3,
                  hop: -abs(sin(p.s * 8)) * 9 * exp(-p.s * 4),
                  open: p.s < 0.5,
                }
              : {};
    pen.seed = 36100;
    at(p.x, y, () => soggy(t, p.k === 'trudge' || p.k === 'dash' ? ph : PI, o), slope * 0.5, f, 1);
    for (let i = 0; i < 48 && wet > 0.02; i++) {
      // drops: a private column, not one centimetre wider than its victim
      const v = t * 1.9 + rnd(i + 300),
        e = floor(v),
        u = v - e,
        r = lerp(-43, 45, (i + rnd(i * 17 + e * 5 + 3)) / 48),
        hit = r * f > -11 && r * f < 37 ? -151 : 0,
        y1 = hit ? y + hit : road(cx + r),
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
    pen.seed = 36800;
    at(
      cx,
      cy,
      () => grump(t, gone ? max(1 - ease(p.k === 'dash' ? p.u * 3 : 1), chase) : 1),
      p.k === 'smug' ? sin(chase * PI) * 0.22 * f : 0,
      1.05,
    );
  }
  function drawBike(t: number) {
    const k = 0.86,
      d = t * 118,
      x = bikeX(t);
    pen.seed = 18000;
    const e = 36,
      ya = road(x - e),
      yb = road(x + e),
      a = atan2(yb - ya, e * 2);
    at(x, (ya + yb) / 2, () => cyclist(t, d / k, a, false), a, k);
  }
  function drawBoat(t: number) {
    const y = WY + lanes.boat,
      x = xl - 330 + wrap(L.boat - xl + 330 - (t - OPENING) * 40, xr - xl + 460);
    pen.seed = 22000;
    at(x, y, () => kayaker(t), 0, -1, 1);
    pen.seed = 23500;
    for (let i = 0; i < 4; i++)
      ink(
        [
          [x - 70 + i * 34, y + 10 + (i % 2) * 5], [x - 54 + i * 34, y + 13 + (i % 2) * 5],
          [x - 40 + i * 34, y + 9 + (i % 2) * 5],
        ],
        1.9,
        { c: C.teal },
      );
    for (let i = 0; i < 3; i++) {
      pen.seed = 24000 + i * 100;
      at(x + 112 + i * 42 + sin(t * 1.6 + i * 2) * 4, y + 3 + (i % 2) * 5, () => duckling(pen, t, i), 0, -1.08, 1.08);
    }
  }
  function drawSwan(t: number) {
    pen.seed = 25000;
    at(
      xl - 80 + wrap(L.swan - xl + 80 + (t - OPENING) * 11, xr - xl + 170),
      WY + lanes.swan,
      () => swan(t),
      0,
      lanes.swanScale,
    );
  }
  function drawRowers(t: number) {
    const y = WY + lanes.row,
      x = xl - 150 + wrap(L.row - xl + 150 + (t - OPENING) * 23, xr - xl + 330);
    pen.seed = 25500;
    for (let i = 0; i < 3; i++) {
      const w = 15 - i * 3 + sin(t * 3 + i * 2) * 3;
      ink(
        [[x + 113 - w, y + 9 + i * 8], [x + 113, y + 7 + i * 8], [x + 113 + w, y + 10 + i * 8]],
        2.8,
        { c: C.yel, a: 0.85 - i * 0.2 },
      );
    }
    at(x, y, () => rowers(t));
    pen.seed = 26500;
    for (let i = 0; i < 5; i++)
      ink(
        [
          [x - 92 + i * 38, y + 13 + (i % 2) * 5], [x - 74 + i * 38, y + 17 + (i % 2) * 5],
          [x - 58 + i * 38, y + 12 + (i % 2) * 5],
        ],
        2,
        { c: C.rain, a: 0.8 },
      );
  }
  function drawCat(t: number, bike: number) {
    const T = 6.5,
      u = wrap(t, T) / T,
      x = L.cat,
      y = road(x) - 31,
      near = clamp(1 - abs(u - 0.66) / 0.13),
      breeze = clamp(1 - abs(bike - x) / 80);
    pen.seed = 27000;
    at(x, y, () => cat(pen, t, near, lerp(-0.12, 0.14, clamp(u * 1.4)) + breeze * 0.2), breeze * 0.06);
    // one note leaves the cellar with ideas of its own
    const p0: Point = [L.door + 20, WY - 74],
      p1: Point = [x - 42, y - 58],
      v = clamp(u / 0.62),
      w = clamp((u - 0.7) / 0.3);
    const nx = lerp(p0[0], p1[0], ease(v)) + (w ? -w * 70 : sin(u * 26) * 6),
      ny = lerp(p0[1], p1[1], v) + sin(v * PI) * -26 - w * 74 + w * w * 20;
    pen.seed = 28000;
    pen.alpha = clamp(u * 10) * (1 - ease((w - 0.6) / 0.4));
    at(nx, ny, () => glyph(1, C.coral), sin(t * 3) * 0.2 - w * 7, 1.12);
    pen.alpha = 1;
    if (w > 0 && w < 0.3)
      at(p1[0] + 6, p1[1], () => {
        for (let i = 0; i < 5; i++) {
          const a = i * 1.26,
            r = 8 + w * 60;
          ink([[cos(a) * r, sin(a) * r], [cos(a) * (r + 7), sin(a) * (r + 7)]], 2.1, { c: C.light ? C.ochre : C.yel });
        }
      });
  }
  function drawDoor(t: number) {
    // light and dancing heads, breathing with the beat
    const b = exp(-wrap(t, 0.5) * 6);
    pen.seed = 30000;
    inside(() => {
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
  function drawWater(t: number) {
    pen.seed = 32000;
    const y = WY + 24,
      D = yb - WY,
      rows = min(15, floor((D - 28) / 9.4));
    for (let i = 0; i < rows; i++) {
      const v = i / rows,
        w = (60 - v * 34) * (0.75 + 0.25 * sin(t * 2.4 + i * 1.9)),
        x = L.door + sin(t * 1.7 + i * 1.3) * (4 + min(i, 8) * 1.6),
        Y = y + 4 + i * 9.4;
      ink(
        [[x - w, Y], [x - w * 0.4, Y + 2.6], [x + w * 0.2, Y - 2], [x + w, Y + 1]],
        4.6 - v * 2.4,
        { c: C.yel, a: 0.95 - v * 0.6 },
      );
    }
    pen.seed = 32500;
    for (let i = 0; i < 6; i++) {
      const w = 15 * (0.7 + 0.3 * sin(t * 2 + i * 2.3)),
        x = L.moon[0] + sin(t * 1.3 + i * 1.7) * 6,
        Y = y + 16 + i * 11;
      ink([[x - w, Y], [x, Y + 2], [x + w, Y]], 2.8, { c: C.yel, a: 0.6 - i * 0.06 });
    } // the moon, in pieces
    const S = xr - xl + 80,
      n = Math.round((S * (D - 26)) / 5600); // glints, drifting off one side and back on the other
    for (let i = 0; i < n; i++) {
      pen.seed = 33000 + i * 4;
      const v = (i * 0.618034 + 0.13) % 1,
        s = xl - 40 + wrap(((i + rnd(i + 200) * 0.7) / n) * S + t * (4 + v * 7), S),
        Y = y + 5 + v * (D - 36),
        l = 13 + v * 11 + rnd(i + 40) * 10,
        a = 0.5 + 0.5 * sin(t * 1.3 + i * 2);
      if (abs(s - L.door) < 60 && v < 0.7) continue;
      ink(
        [[s - l, Y], [s - l * 0.5, Y - 3.4], [s, Y], [s + l * 0.5, Y - 3], [s + l, Y + 0.5]],
        1.7,
        { a: 0.25 + a * 0.6, c: i % 3 ? C.ink : C.rain },
      );
    }
  }

  return {
    /** The sky clears for the words, so clouds fade separately. */
    clouds(t: number, alpha: number) {
      if (alpha <= 0) return;
      L.clouds.forEach((c, i) => {
        pen.seed = 5000 + i * 100;
        pen.alpha = alpha;
        cloud(t, c, 5 - i * 2);
      });
      pen.alpha = 1;
    },
    /** Back to front. */
    cast(t: number) {
      pen.seed = 6000;
      swift(t, 0);
      pen.seed = 6100;
      swift(t, 1);
      drawDoor(t);
      drawWater(t);
      drawCat(t, bikeX(t));
      drawRain(t);
      drawBike(t);
      music(t);
      pen.seed = 8000;
      lovers(t);
      drawWalker(t);
      drawBass(t);
      if (L.bridge) drawSwan(t);
      drawBoat(t);
      drawRowers(t);
      if (!L.bridge) drawSwan(t);
      fish(t);
    },
  };
}
