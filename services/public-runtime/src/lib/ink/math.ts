/** Small numeric helpers shared by everything drawn with the ink pen. */
export const TAU = Math.PI * 2;
export const lerp = (a: number, b: number, u: number) => a + (b - a) * u;
export const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const wrap = (t: number, period: number) => ((t % period) + period) % period;

export const ease = (value: number) => {
  const u = clamp(value);
  return u * u * (3 - 2 * u);
};

/** Springy overshoot that settles on 1. */
export const pop = (u: number) => (u <= 0 ? 0 : u >= 1.4 ? 1 : 1 - Math.exp(-5.5 * u) * Math.cos(11 * u));

/** Integer hash in 0..1. Every wobble derives from it, so a drawing is the same on each visit. */
export function hash(value: number): number {
  let n = value;
  n = Math.imul(n ^ (n >>> 15), 2246822519);
  n = Math.imul(n ^ (n >>> 13), 3266489917);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

export const rnd = (k: number) => hash(k * 7927 + 13);

/** Smooth 1D noise in -1..1. */
export const wob = (s: number, x: number) => {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);
  return lerp(hash(s + i * 374761), hash(s + (i + 1) * 374761), u) * 2 - 1;
};
