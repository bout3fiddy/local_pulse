import { createColors } from "picocolors";

import { getColorEnabled } from "../runtime/output-mode";

// Force-enabled so tests (non-TTY) can verify ANSI is applied; TTY gating
// happens once in setColorEnabled(...) at src/index.ts:main().
const pc = createColors(true);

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
  code: StyleFn;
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
  code: identity,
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
  code: pc.cyan,
};

export function makeStyles(enabled: boolean): Styles {
  return enabled ? COLORED : MONOCHROME;
}

/** Resolve the active styles for the current command invocation. */
export function currentStyles(): Styles {
  return makeStyles(getColorEnabled());
}
