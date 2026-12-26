/**
 * One wobbly pen, shared by the homepage canal, the city table rules and the footer.
 * Lines swell, overshoot and "boil" between a few variants, seeded so redraws match.
 */
import { TAU, clamp, hash, lerp, wob } from './math';
import type { InkPalette } from './palette';

const { sin, cos, min, max, PI, hypot } = Math;

export type Point = [x: number, y: number];
export type Stroke = Point[];

/** Number of line variants cycled through to make a still drawing feel alive. */
export const BOILS = 4;

interface InkOptions {
  /** Points are already smoothed. */
  raw?: boolean;
  closed?: boolean;
  /** Straight runs instead of a spline. */
  poly?: boolean;
  /** No taper at the ends. */
  blunt?: boolean;
  /** Steady pressure, for lettering. */
  even?: boolean;
  /** Jitter. */
  j?: number;
  a?: number;
  c?: string;
}

interface WashOptions {
  a?: number;
  /** Scale, edge roughness and misregistration of the dab. */
  k?: number;
  r?: number;
  dx?: number;
  dy?: number;
  boil?: boolean;
}

interface ScribbleOptions {
  ang?: number;
  gap?: number;
  w?: number;
  a?: number;
  dx?: number;
  dy?: number;
}

interface ShapeOptions extends WashOptions {
  raw?: boolean;
  poly?: boolean;
  /** Skip the opaque paper under the shape. */
  paper?: boolean;
  fill?: string;
  j?: number;
  c?: string;
  /** Go round the outline a second time. */
  dbl?: boolean;
}

export type Pen = ReturnType<typeof createPen>;

export function smooth(p: Stroke, closed?: boolean, poly?: boolean) {
  // loose spline (or straight runs) through the points
  const n = p.length,
    out: Stroke = [],
    m = closed ? n : n - 1;
  for (let i = 0; i < m; i++) {
    const a = p[(i - 1 + n) % n],
      b = p[i],
      c = p[(i + 1) % n],
      d = p[(i + 2) % n];
    const p0 = !closed && i === 0 ? b : a,
      p3 = !closed && i === n - 2 ? c : d;
    const k = clamp(Math.ceil(hypot(c[0] - b[0], c[1] - b[1]) / 5), 2, poly ? 40 : 14);
    for (let j = 0; j < k; j++) {
      const u = j / k,
        u2 = u * u,
        u3 = u2 * u;
      if (poly) out.push([lerp(b[0], c[0], u), lerp(b[1], c[1], u)]);
      else {
        const h1 = 2 * u3 - 3 * u2 + 1,
          h2 = u3 - 2 * u2 + u,
          h3 = 3 * u2 - 2 * u3,
          h4 = u3 - u2,
          T = 0.46;
        out.push([
          h1 * b[0] + h2 * T * (c[0] - p0[0]) + h3 * c[0] + h4 * T * (p3[0] - b[0]),
          h1 * b[1] + h2 * T * (c[1] - p0[1]) + h3 * c[1] + h4 * T * (p3[1] - b[1]),
        ]);
      }
    }
  }
  if (!closed) out.push(p[n - 1]);
  return out;
}

export const oval = (x: number, y: number, rx: number, ry = rx, n = 9, r = 0) =>
  Array.from({ length: n }, (_, i): Point => {
    const a = (i / n) * TAU - 2,
      X = cos(a) * rx,
      Y = sin(a) * ry;
    return [x + X * cos(r) - Y * sin(r), y + X * sin(r) + Y * cos(r)];
  });

export function createPen(g: CanvasRenderingContext2D, palette: InkPalette, heft = 1) {
  const C = palette;
  /** `seed` picks the wobble, `boil` its variant, `alpha` fades whatever is drawn next. */
  const pen = { g, palette, heft, seed: 0, boil: 0, alpha: 1 };

  function trace(d: Stroke) {
    g.beginPath();
    g.moveTo(d[0][0], d[0][1]);
    for (let i = 1; i < d.length; i++) g.lineTo(d[i][0], d[i][1]);
    g.closePath();
  }
  // A pen line: pressure swells and fades, the hand never quite repeats itself
  function ink(pts: Stroke, w = 2, o: InkOptions = {}) {
    let d = o.raw ? pts : smooth(pts, o.closed, o.poly);
    if (o.closed) d = d.concat(d.slice(0, min(3, d.length))); // overshoot the join like a real sketch
    const n = d.length;
    if (n < 2) return;
    const s = ++pen.seed * 131,
      b = s + (pen.boil + 1) * 99991,
      J = o.j ?? 0.8,
      lw = w * pen.heft,
      A: Stroke = [],
      B: Stroke = [];
    let len = 0,
      tot = 0;
    for (let i = 1; i < n; i++) tot += hypot(d[i][0] - d[i - 1][0], d[i][1] - d[i - 1][1]);
    const tp = o.blunt ? 0.1 : min(16, tot * 0.4) || 1;
    for (let i = 0; i < n; i++) {
      const p = d[max(0, i - 1)],
        q = d[min(n - 1, i + 1)];
      let tx = q[0] - p[0],
        ty = q[1] - p[1];
      const m = hypot(tx, ty) || 1;
      tx /= m;
      ty /= m;
      if (i) len += hypot(d[i][0] - d[i - 1][0], d[i][1] - d[i - 1][1]);
      const e = o.closed ? 1 : min(1, 0.3 + len / tp, 0.3 + (tot - len) / tp);
      const off = J * (wob(s, len / 24) + 0.62 * wob(b, len / 15)),
        hw =
          lw *
          e *
          (o.even
            ? 0.5 + 0.045 * wob(s + 5, len / 40) + 0.02 * wob(b + 9, len / 16)
            : 0.5 + 0.2 * wob(s + 5, len / 34) + 0.08 * wob(b + 9, len / 9));
      const x = d[i][0] - ty * off,
        y = d[i][1] + tx * off;
      A.push([x - ty * hw, y + tx * hw]);
      B.push([x + ty * hw, y - tx * hw]);
    }
    g.globalAlpha = pen.alpha * (o.a ?? 1);
    g.fillStyle = o.c || C.ink;
    trace(A.concat(B.reverse()));
    g.fill();
    g.globalAlpha = 1;
  }
  // Loose watercolour dab: slightly the wrong size, slightly in the wrong place
  function wash(d: Stroke, c: string, o: WashOptions = {}) {
    let cx = 0,
      cy = 0;
    d.forEach((p) => {
      cx += p[0];
      cy += p[1];
    });
    cx /= d.length;
    cy /= d.length;
    const s = ++pen.seed * 173 + pen.boil * (o.boil ? 31 : 0),
      k = o.k ?? 0.95,
      r = o.r ?? 1.5,
      dx = o.dx ?? 2.4,
      dy = o.dy ?? 1.8;
    const q = d.map((p, i): Point => {
      const u = i / d.length,
        e = sin(u * PI) ** 0.5;
      return [
        cx + (p[0] - cx) * k + dx + wob(s, i / 3) * r * e,
        cy + (p[1] - cy) * k + dy + wob(s + 77, i / 3) * r * e,
      ];
    });
    g.fillStyle = g.strokeStyle = c;
    g.globalAlpha = pen.alpha * (o.a ?? C.wa);
    trace(q);
    g.fill();
    g.globalAlpha *= 0.45;
    g.lineWidth = 1.1;
    g.stroke();
    g.globalAlpha = 1;
  }
  // Coloured-pencil scribble kept roughly inside a shape
  function scribble(d: Stroke, c: string, o: ScribbleOptions = {}) {
    const ang = o.ang ?? -0.9,
      gap = o.gap ?? 5,
      ca = cos(ang),
      sa = sin(ang);
    let u0 = 1e9,
      u1 = -1e9,
      v0 = 1e9,
      v1 = -1e9;
    d.forEach(([x, y]) => {
      const u = x * ca + y * sa,
        v = -x * sa + y * ca;
      u0 = min(u0, u);
      u1 = max(u1, u);
      v0 = min(v0, v);
      v1 = max(v1, v);
    });
    const s = ++pen.seed * 57,
      z: Stroke = [];
    let i = 0;
    for (let v = v0 - 2; v < v1 + 2; v += gap * (0.75 + 0.5 * hash(s + i)), i++) {
      const u = i % 2 ? u1 + 3 : u0 - 3;
      z.push([u * ca - v * sa, u * sa + v * ca]);
    }
    if (z.length < 3) return;
    g.save();
    g.translate(o.dx ?? 3, o.dy ?? 2);
    trace(d);
    g.clip();
    ink(z, o.w ?? 2.6, { c, a: o.a ?? C.wa, poly: true, j: 1.2 });
    g.restore();
  }
  function shape(pts: Stroke, w: number, c: string | null, o: ShapeOptions = {}) {
    const d = o.raw ? pts : smooth(pts, true, o.poly);
    if (o.paper !== false) {
      g.fillStyle = o.fill || C.paper;
      trace(d);
      g.fill();
    }
    if (c) wash(d, c, o);
    if (w) {
      ink(d, w, { raw: true, closed: true, j: o.j, c: o.c });
      if (o.dbl) ink(d, w * 0.5, { raw: true, closed: true, j: 2.4, a: 0.5 });
    }
  }
  const blot = (pts: Stroke, c?: string, a = 1) => {
    g.fillStyle = c || C.ink;
    g.globalAlpha = pen.alpha * a;
    trace(smooth(pts, true));
    g.fill();
    g.globalAlpha = 1;
  };
  const dot = (x: number, y: number, r: number, c?: string, a = 1) => {
    g.fillStyle = c || C.ink;
    g.globalAlpha = pen.alpha * a;
    g.beginPath();
    g.arc(x, y, r, 0, TAU);
    g.fill();
    g.globalAlpha = 1;
  };
  const at = (x: number, y: number, fn: () => void, r = 0, sx = 1, sy = sx) => {
    g.save();
    g.translate(x, y);
    if (r) g.rotate(r);
    if (sx !== 1 || sy !== 1) g.scale(sx, sy);
    fn();
    g.restore();
  };

  return Object.assign(pen, { trace, ink, wash, scribble, shape, blot, dot, at });
}
