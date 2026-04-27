import pc from "picocolors";

export type StyleFn = (s: string) => string;

export interface Styles {
  title: StyleFn;
  date: StyleFn;
  dim: StyleFn;
  url: StyleFn;
  sep: StyleFn;
  hint: StyleFn;
  section: StyleFn;
  ok: StyleFn;
  warn: StyleFn;
  err: StyleFn;
  icon: StyleFn;
}

const identity: StyleFn = (s) => s;

export const MONOCHROME: Styles = {
  title: identity,
  date: identity,
  dim: identity,
  url: identity,
  sep: identity,
  hint: identity,
  section: identity,
  ok: identity,
  warn: identity,
  err: identity,
  icon: identity,
};

const COLORED: Styles = {
  title: pc.bold,
  date: pc.cyan,
  dim: pc.dim,
  url: pc.dim,
  sep: pc.dim,
  hint: pc.dim,
  section: (s) => pc.bold(pc.yellow(s)),
  ok: pc.green,
  warn: pc.yellow,
  err: pc.red,
  icon: identity,
};

export function makeStyles(enabled: boolean): Styles {
  return enabled ? COLORED : MONOCHROME;
}
